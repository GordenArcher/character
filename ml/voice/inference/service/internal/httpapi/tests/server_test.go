package httpapi_test

import (
	"encoding/base64"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/GordenArcher/character/ml/voice/inference/service/internal/httpapi"
	"github.com/GordenArcher/character/ml/voice/inference/service/internal/worker"
)

const (
	testRequestID    = "3a820d34-96a1-4633-93ea-e99d9d4db91a"
	testSampleRateHz = 32000
	testSampleCount  = 2
)

type fakeWorker struct {
	ready      bool
	requests   []worker.SpeechRequest
	eventTypes []string
}

func (fake *fakeWorker) Ready() bool {
	return fake.ready
}

func (fake *fakeWorker) Stream(
	request worker.SpeechRequest,
	send func([]byte) error,
) error {
	fake.requests = append(fake.requests, request)
	audio := base64.StdEncoding.EncodeToString([]byte{1, 0, 2, 0})
	events := []map[string]any{
		{
			"type":             "speech.started",
			"request_id":       request.RequestID,
			"voice_profile_id": request.VoiceProfile,
			"sample_rate_hz":   testSampleRateHz,
			"channels":         1,
			"encoding":         "pcm_s16le",
		},
		{
			"type":                "audio.chunk",
			"request_id":          request.RequestID,
			"sequence":            0,
			"start_sample":        0,
			"samples_per_channel": testSampleCount,
			"audio_base64":        audio,
		},
		{
			"type":          "speech.completed",
			"request_id":    request.RequestID,
			"total_samples": testSampleCount,
		},
	}

	for _, event := range events {
		encoded, err := json.Marshal(event)
		if err != nil {
			return err
		}
		fake.eventTypes = append(fake.eventTypes, event["type"].(string))
		if err := send(append(encoded, '\n')); err != nil {
			return err
		}
	}
	return nil
}

func TestSuccessEnvelopesOmitErrors(t *testing.T) {
	handler := httpapi.NewHandler(&fakeWorker{ready: true})
	for _, route := range []string{"/health", "/v1/voices"} {
		response := httptest.NewRecorder()
		handler.ServeHTTP(response, httptest.NewRequest(http.MethodGet, route, nil))

		var payload map[string]any
		if err := json.Unmarshal(response.Body.Bytes(), &payload); err != nil {
			t.Fatal(err)
		}
		if payload["status"] != "success" {
			t.Fatalf("%s returned status %v", route, payload["status"])
		}
		if _, exists := payload["data"]; !exists {
			t.Fatalf("%s omitted data", route)
		}
		if _, exists := payload["errors"]; exists {
			t.Fatalf("%s included errors on success", route)
		}
	}
}

func TestErrorEnvelopeOmitsData(t *testing.T) {
	handler := httpapi.NewHandler(&fakeWorker{ready: false})
	response := httptest.NewRecorder()
	handler.ServeHTTP(
		response,
		httptest.NewRequest(http.MethodGet, "/health", nil),
	)

	var payload map[string]any
	if err := json.Unmarshal(response.Body.Bytes(), &payload); err != nil {
		t.Fatal(err)
	}
	if response.Code != http.StatusServiceUnavailable {
		t.Fatalf("expected 503, got %d", response.Code)
	}
	if payload["status"] != "error" {
		t.Fatalf("expected error status, got %v", payload["status"])
	}
	if _, exists := payload["data"]; exists {
		t.Fatal("error response included data")
	}
	if _, exists := payload["errors"]; !exists {
		t.Fatal("error response omitted errors")
	}
}

func TestSpeechStreamsEventsAndAppliesContractDefaults(t *testing.T) {
	speechWorker := &fakeWorker{ready: true}
	handler := httpapi.NewHandler(speechWorker)
	body := `{"schema_version":"1.0","request_id":"` + testRequestID +
		`","voice_profile_id":"mabel","text":"Hello there."}`
	response := httptest.NewRecorder()
	handler.ServeHTTP(
		response,
		httptest.NewRequest(
			http.MethodPost,
			"/v1/speech",
			strings.NewReader(body),
		),
	)

	if response.Code != http.StatusOK {
		t.Fatalf("expected 200, got %d", response.Code)
	}
	if got := response.Header().Get("Content-Type"); got != "application/x-ndjson" {
		t.Fatalf("unexpected content type %q", got)
	}
	if got := strings.TrimSpace(response.Body.String()); got == "" {
		t.Fatal("speech response was empty")
	}
	if len(speechWorker.requests) != 1 {
		t.Fatalf("expected one worker request, got %d", len(speechWorker.requests))
	}
	got := speechWorker.requests[0]
	if got.Language != "en" || !got.Stream {
		t.Fatalf("unexpected default request values: %+v", got)
	}
	if strings.Join(speechWorker.eventTypes, ",") !=
		"speech.started,audio.chunk,speech.completed" {
		t.Fatalf("unexpected event sequence: %v", speechWorker.eventTypes)
	}
}

func TestUnavailableVoiceDoesNotCallWorker(t *testing.T) {
	speechWorker := &fakeWorker{ready: true}
	handler := httpapi.NewHandler(speechWorker)
	body := `{"schema_version":"1.0","request_id":"` + testRequestID +
		`","voice_profile_id":"preset","text":"Hello there."}`
	response := httptest.NewRecorder()
	handler.ServeHTTP(
		response,
		httptest.NewRequest(
			http.MethodPost,
			"/v1/speech",
			strings.NewReader(body),
		),
	)

	var event map[string]any
	if err := json.Unmarshal(response.Body.Bytes(), &event); err != nil {
		t.Fatal(err)
	}
	if response.Code != http.StatusNotFound ||
		event["type"] != "error" ||
		event["code"] != "PROFILE_UNAVAILABLE" {
		t.Fatalf("unexpected unavailable profile response: %d %v", response.Code, event)
	}
	if len(speechWorker.requests) != 0 {
		t.Fatal("unavailable profile reached the model worker")
	}
}

func TestValidationErrorDoesNotEchoRequestText(t *testing.T) {
	handler := httpapi.NewHandler(&fakeWorker{ready: true})
	body := `{"schema_version":"1.0","request_id":"` + testRequestID +
		`","voice_profile_id":"mabel","text":"private phrase","unexpected":"private marker"}`
	response := httptest.NewRecorder()
	handler.ServeHTTP(
		response,
		httptest.NewRequest(
			http.MethodPost,
			"/v1/speech",
			strings.NewReader(body),
		),
	)

	if response.Code != http.StatusUnprocessableEntity {
		t.Fatalf("expected 422, got %d", response.Code)
	}
	if strings.Contains(response.Body.String(), "private marker") ||
		strings.Contains(response.Body.String(), "private phrase") {
		t.Fatal("validation response echoed private request data")
	}
	var payload map[string]any
	if err := json.Unmarshal(response.Body.Bytes(), &payload); err != nil {
		t.Fatal(err)
	}
	if _, exists := payload["data"]; exists {
		t.Fatal("error response included data")
	}
	if _, exists := payload["errors"]; !exists {
		t.Fatal("error response omitted errors")
	}
}

func TestNullOptionalValuesAreRejected(t *testing.T) {
	for _, extra := range []string{`,"language":null`, `,"stream":null`} {
		handler := httpapi.NewHandler(&fakeWorker{ready: true})
		body := `{"schema_version":"1.0","request_id":"` + testRequestID +
			`","voice_profile_id":"mabel","text":"Hello."` + extra + `}`
		response := httptest.NewRecorder()
		handler.ServeHTTP(
			response,
			httptest.NewRequest(
				http.MethodPost,
				"/v1/speech",
				strings.NewReader(body),
			),
		)
		if response.Code != http.StatusUnprocessableEntity {
			t.Fatalf("expected 422 for null optional field, got %d", response.Code)
		}
	}
}
