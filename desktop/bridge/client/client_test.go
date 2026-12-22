package client_test

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/GordenArcher/character/desktop/bridge/client"
	"github.com/GordenArcher/character/desktop/bridge/contract"
	"github.com/GordenArcher/character/desktop/bridge/stream"
)

func writeJSON(t *testing.T, writer http.ResponseWriter, status int, payload any) {
	t.Helper()
	writer.Header().Set("Content-Type", "application/json")
	writer.WriteHeader(status)
	if err := json.NewEncoder(writer).Encode(payload); err != nil {
		t.Fatalf("could not encode test response: %v", err)
	}
}

func envelopePayload(status int, code string, data any) map[string]any {
	statusText := "success"
	if status >= http.StatusBadRequest {
		statusText = "error"
	}
	payload := map[string]any{
		"status":      statusText,
		"http_status": status,
		"message":     "test response",
		"code":        code,
		"request_id":  "3a820d34-96a1-4633-93ea-e99d9d4db91a",
		"meta":        map[string]any{},
	}
	if status < http.StatusBadRequest {
		payload["data"] = data
	}
	return payload
}

func TestHealthAndVoiceSelection(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(writer http.ResponseWriter, request *http.Request) {
		switch request.URL.Path {
		case "/health":
			writeJSON(t, writer, http.StatusOK, envelopePayload(
				http.StatusOK,
				"VOICE_READY",
				map[string]bool{"ready": true},
			))
		case "/v1/voices":
			writeJSON(t, writer, http.StatusOK, envelopePayload(
				http.StatusOK,
				"VOICE_PROFILES_READY",
				map[string]any{
					"profiles": []map[string]string{
						{
							"id":            "mabel",
							"display_name":  "Mabel",
							"language":      "en",
							"model_version": "gpt-sovits-v2Pro-finetuned",
							"status":        "ready",
						},
						{
							"id":            "training",
							"display_name":  "Training",
							"language":      "en",
							"model_version": "unavailable",
							"status":        "training",
						},
					},
				},
			))
		default:
			http.NotFound(writer, request)
		}
	}))
	defer server.Close()

	voiceClient, err := client.New(client.Config{BaseURL: server.URL})
	if err != nil {
		t.Fatal(err)
	}
	health, err := voiceClient.Health(context.Background())
	if err != nil || !health.Ready {
		t.Fatalf("expected ready health, got %+v, %v", health, err)
	}
	profile, err := voiceClient.SelectVoice(context.Background(), "mabel")
	if err != nil || profile.ID != "mabel" {
		t.Fatalf("expected selected profile, got %+v, %v", profile, err)
	}

	for _, profileID := range []string{"preset", "training"} {
		_, err := voiceClient.SelectVoice(context.Background(), profileID)
		var apiError *contract.APIError
		if !errors.As(err, &apiError) || apiError.Code != "PROFILE_UNAVAILABLE" {
			t.Fatalf("expected unavailable profile error for %q, got %v", profileID, err)
		}
	}
}

func TestSynthesizeStreamsValidatedEvents(t *testing.T) {
	var received map[string]any
	server := httptest.NewServer(http.HandlerFunc(func(writer http.ResponseWriter, request *http.Request) {
		if request.Method != http.MethodPost || request.URL.Path != "/v1/speech" {
			http.NotFound(writer, request)
			return
		}
		if request.Header.Get("Content-Type") != "application/json" {
			t.Fatal("speech request did not declare JSON")
		}
		if err := json.NewDecoder(request.Body).Decode(&received); err != nil {
			t.Fatalf("could not decode speech request: %v", err)
		}

		requestID, _ := received["request_id"].(string)
		writer.Header().Set("Content-Type", "application/x-ndjson")
		events := []map[string]any{
			{
				"type":             "speech.started",
				"request_id":       requestID,
				"voice_profile_id": "mabel",
				"sample_rate_hz":   32000,
				"channels":         1,
				"encoding":         "pcm_s16le",
			},
			{
				"type":                "audio.chunk",
				"request_id":          requestID,
				"sequence":            0,
				"start_sample":        0,
				"samples_per_channel": 2,
				"audio_base64":        base64.StdEncoding.EncodeToString([]byte{1, 0, 2, 0}),
			},
			{
				"type":                "audio.chunk",
				"request_id":          requestID,
				"sequence":            1,
				"start_sample":        2,
				"samples_per_channel": 1,
				"audio_base64":        base64.StdEncoding.EncodeToString([]byte{3, 0}),
			},
			{
				"type":          "speech.completed",
				"request_id":    requestID,
				"total_samples": 3,
			},
		}
		for _, event := range events {
			if err := json.NewEncoder(writer).Encode(event); err != nil {
				t.Fatalf("could not encode test event: %v", err)
			}
		}
	}))
	defer server.Close()

	voiceClient, err := client.New(client.Config{BaseURL: server.URL})
	if err != nil {
		t.Fatal(err)
	}
	var pcm []byte
	completed, err := voiceClient.Synthesize(
		context.Background(),
		contract.SpeechRequest{
			VoiceProfileID: "mabel",
			Text:           "Hello.",
			Language:       "en",
		},
		stream.Callbacks{
			OnAudio: func(chunk stream.AudioChunk) error {
				pcm = append(pcm, chunk.PCM16LE...)
				return nil
			},
		},
	)
	if err != nil {
		t.Fatal(err)
	}
	if completed.TotalSamples != 3 || string(pcm) != string([]byte{1, 0, 2, 0, 3, 0}) {
		t.Fatalf("unexpected speech result: %+v, PCM %v", completed, pcm)
	}
	if received["schema_version"] != "1.0" ||
		received["voice_profile_id"] != "mabel" ||
		received["text"] != "Hello." ||
		received["language"] != "en" {
		t.Fatalf("unexpected speech request body: %v", received)
	}
	if _, exists := received["stream"]; exists {
		t.Fatalf("default stream=false should be omitted from JSON: %v", received)
	}
}

func TestSynthesizeSurfacesValidationEnvelopeError(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(writer http.ResponseWriter, _ *http.Request) {
		payload := envelopePayload(
			http.StatusUnprocessableEntity,
			"INVALID_REQUEST",
			nil,
		)
		payload["errors"] = map[string][]string{"text": {"Text is invalid."}}
		writeJSON(t, writer, http.StatusUnprocessableEntity, payload)
	}))
	defer server.Close()

	voiceClient, err := client.New(client.Config{BaseURL: server.URL})
	if err != nil {
		t.Fatal(err)
	}
	_, err = voiceClient.Synthesize(
		context.Background(),
		contract.SpeechRequest{VoiceProfileID: "mabel", Text: "Hello."},
		stream.Callbacks{},
	)
	var apiError *contract.APIError
	if !errors.As(err, &apiError) ||
		apiError.Code != "INVALID_REQUEST" ||
		apiError.HTTPStatus != http.StatusUnprocessableEntity ||
		len(apiError.Errors["text"]) != 1 {
		t.Fatalf("expected validation envelope error, got %v", err)
	}
}

func TestSynthesizeSurfacesNDJSONProfileError(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(writer http.ResponseWriter, request *http.Request) {
		var received map[string]any
		if err := json.NewDecoder(request.Body).Decode(&received); err != nil {
			t.Fatalf("could not decode speech request: %v", err)
		}
		requestID, _ := received["request_id"].(string)
		writer.Header().Set("Content-Type", "application/x-ndjson")
		writer.WriteHeader(http.StatusNotFound)
		_ = json.NewEncoder(writer).Encode(map[string]any{
			"type":       "error",
			"request_id": requestID,
			"code":       "PROFILE_UNAVAILABLE",
			"message":    "The requested voice profile is unavailable.",
			"retryable":  false,
		})
	}))
	defer server.Close()

	voiceClient, err := client.New(client.Config{BaseURL: server.URL})
	if err != nil {
		t.Fatal(err)
	}
	_, err = voiceClient.Synthesize(
		context.Background(),
		contract.SpeechRequest{VoiceProfileID: "preset", Text: "Hello."},
		stream.Callbacks{},
	)
	var apiError *contract.APIError
	if !errors.As(err, &apiError) ||
		apiError.Code != "PROFILE_UNAVAILABLE" ||
		apiError.HTTPStatus != http.StatusNotFound {
		t.Fatalf("expected profile error, got %v", err)
	}
}

func TestSynthesizeSurfacesStreamErrorEvent(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(writer http.ResponseWriter, request *http.Request) {
		var received map[string]any
		if err := json.NewDecoder(request.Body).Decode(&received); err != nil {
			t.Fatalf("could not decode speech request: %v", err)
		}
		requestID, _ := received["request_id"].(string)
		writer.Header().Set("Content-Type", "application/x-ndjson")
		for _, event := range []map[string]any{
			{
				"type":             "speech.started",
				"request_id":       requestID,
				"voice_profile_id": "mabel",
				"sample_rate_hz":   32000,
				"channels":         1,
				"encoding":         "pcm_s16le",
			},
			{
				"type":       "error",
				"request_id": requestID,
				"code":       "INFERENCE_FAILED",
				"message":    "Speech generation failed.",
				"retryable":  true,
			},
		} {
			if err := json.NewEncoder(writer).Encode(event); err != nil {
				t.Fatalf("could not encode test event: %v", err)
			}
		}
	}))
	defer server.Close()

	voiceClient, err := client.New(client.Config{BaseURL: server.URL})
	if err != nil {
		t.Fatal(err)
	}
	_, err = voiceClient.Synthesize(
		context.Background(),
		contract.SpeechRequest{VoiceProfileID: "mabel", Text: "Hello."},
		stream.Callbacks{},
	)
	var apiError *contract.APIError
	if !errors.As(err, &apiError) ||
		apiError.Code != "INFERENCE_FAILED" ||
		!apiError.Retryable {
		t.Fatalf("expected retryable stream error, got %v", err)
	}
}

func TestSynthesizeHonorsContextCancellation(t *testing.T) {
	release := make(chan struct{})
	server := httptest.NewServer(http.HandlerFunc(func(_ http.ResponseWriter, _ *http.Request) {
		<-release
	}))
	defer server.Close()
	defer close(release)

	voiceClient, err := client.New(client.Config{BaseURL: server.URL})
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Millisecond)
	defer cancel()
	_, err = voiceClient.Synthesize(
		ctx,
		contract.SpeechRequest{VoiceProfileID: "mabel", Text: "Hello."},
		stream.Callbacks{},
	)
	if !errors.Is(err, context.DeadlineExceeded) {
		t.Fatalf("expected context deadline error, got %v", err)
	}
}

func TestSynthesizeSerializesStreamOptIn(t *testing.T) {
	var received map[string]any
	server := httptest.NewServer(http.HandlerFunc(func(writer http.ResponseWriter, request *http.Request) {
		if err := json.NewDecoder(request.Body).Decode(&received); err != nil {
			t.Fatalf("could not decode speech request: %v", err)
		}
		requestID, _ := received["request_id"].(string)
		writer.Header().Set("Content-Type", "application/x-ndjson")
		for _, event := range []map[string]any{
			{
				"type":             "speech.started",
				"request_id":       requestID,
				"voice_profile_id": "mabel",
				"sample_rate_hz":   32000,
				"channels":         1,
				"encoding":         "pcm_s16le",
			},
			{
				"type":                "audio.chunk",
				"request_id":          requestID,
				"sequence":            0,
				"start_sample":        0,
				"samples_per_channel": 1,
				"audio_base64":        base64.StdEncoding.EncodeToString([]byte{1, 0}),
			},
			{
				"type":          "speech.completed",
				"request_id":    requestID,
				"total_samples": 1,
			},
		} {
			if err := json.NewEncoder(writer).Encode(event); err != nil {
				t.Fatalf("could not encode test event: %v", err)
			}
		}
	}))
	defer server.Close()

	voiceClient, err := client.New(client.Config{BaseURL: server.URL})
	if err != nil {
		t.Fatal(err)
	}
	_, err = voiceClient.Synthesize(
		context.Background(),
		contract.SpeechRequest{
			VoiceProfileID: "mabel",
			Text:           "Hello.",
			Stream:         true,
		},
		stream.Callbacks{},
	)
	if err != nil {
		t.Fatal(err)
	}
	if received["stream"] != true {
		t.Fatalf("stream opt-in was not serialized: %v", received)
	}
}

func TestNewRejectsInvalidBaseURL(t *testing.T) {
	if _, err := client.New(client.Config{BaseURL: "not-a-url"}); err == nil {
		t.Fatal("expected invalid base URL to fail")
	}
}
