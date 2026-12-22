package main

import (
	"encoding/base64"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

type capturedEvent struct {
	name string
	data any
}

type fakeEmitter struct {
	mu     sync.Mutex
	events []capturedEvent
	notify chan struct{}
}

func newFakeEmitter() *fakeEmitter {
	return &fakeEmitter{notify: make(chan struct{}, 1)}
}

func (emitter *fakeEmitter) Emit(name string, data ...any) bool {
	var payload any
	if len(data) == 1 {
		payload = data[0]
	} else if len(data) > 1 {
		payload = data
	}
	emitter.mu.Lock()
	emitter.events = append(emitter.events, capturedEvent{name: name, data: payload})
	emitter.mu.Unlock()
	select {
	case emitter.notify <- struct{}{}:
	default:
	}
	return false
}

func (emitter *fakeEmitter) snapshot() []capturedEvent {
	emitter.mu.Lock()
	defer emitter.mu.Unlock()
	return append([]capturedEvent(nil), emitter.events...)
}

func (emitter *fakeEmitter) waitFor(
	t *testing.T,
	predicate func(capturedEvent) bool,
) capturedEvent {
	t.Helper()
	deadline := time.After(3 * time.Second)
	for {
		for _, event := range emitter.snapshot() {
			if predicate(event) {
				return event
			}
		}
		select {
		case <-emitter.notify:
		case <-deadline:
			t.Fatal("timed out waiting for shell event")
		}
	}
}

func writeJSON(writer http.ResponseWriter, status int, payload any) {
	writer.Header().Set("Content-Type", "application/json")
	writer.WriteHeader(status)
	_ = json.NewEncoder(writer).Encode(payload)
}

func envelope(status int, data any) map[string]any {
	statusText := "success"
	if status >= http.StatusBadRequest {
		statusText = "error"
	}
	payload := map[string]any{
		"status":      statusText,
		"http_status": status,
		"message":     "test response",
		"code":        "TEST",
		"request_id":  "3a820d34-96a1-4633-93ea-e99d9d4db91a",
		"meta":        map[string]any{},
	}
	payload["data"] = data
	return payload
}

func TestGetSnapshotListsProfiles(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(writer http.ResponseWriter, request *http.Request) {
		switch request.URL.Path {
		case "/health":
			writeJSON(writer, http.StatusOK, envelope(http.StatusOK, map[string]bool{"ready": true}))
		case "/v1/voices":
			writeJSON(writer, http.StatusOK, envelope(http.StatusOK, map[string]any{
				"profiles": []map[string]string{
					{
						"id":            "mabel",
						"display_name":  "Mabel",
						"language":      "en",
						"model_version": "gpt-sovits-v2Pro-finetuned",
						"status":        "ready",
					},
				},
			}))
		default:
			http.NotFound(writer, request)
		}
	}))
	defer server.Close()

	service, err := NewShellService(server.URL, newFakeEmitter())
	if err != nil {
		t.Fatal(err)
	}
	snapshot := service.GetSnapshot()
	if !snapshot.Reachable || len(snapshot.Profiles) != 1 {
		t.Fatalf("unexpected snapshot: %+v", snapshot)
	}
	profile := snapshot.Profiles[0]
	if profile.ID != "mabel" || profile.Status != "ready" {
		t.Fatalf("unexpected profile view: %+v", profile)
	}
}

func TestGetSnapshotReportsOfflineService(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(http.ResponseWriter, *http.Request) {}))
	url := server.URL
	server.Close()

	service, err := NewShellService(url, newFakeEmitter())
	if err != nil {
		t.Fatal(err)
	}
	snapshot := service.GetSnapshot()
	if snapshot.Reachable {
		t.Fatalf("expected unreachable snapshot: %+v", snapshot)
	}
	if snapshot.ErrorMessage == "" || snapshot.ErrorCode != "SERVICE_UNAVAILABLE" {
		t.Fatalf("expected service unavailable details: %+v", snapshot)
	}
}

func TestSpeakEmitsWAVAudioAfterValidatedStream(t *testing.T) {
	emitter := newFakeEmitter()
	requestReceived := make(chan map[string]any, 1)
	server := httptest.NewServer(http.HandlerFunc(func(writer http.ResponseWriter, request *http.Request) {
		switch request.URL.Path {
		case "/v1/voices":
			writeJSON(writer, http.StatusOK, envelope(http.StatusOK, map[string]any{
				"profiles": []map[string]string{
					{
						"id":            "mabel",
						"display_name":  "Mabel",
						"language":      "en",
						"model_version": "gpt-sovits-v2Pro-finetuned",
						"status":        "ready",
					},
				},
			}))
		case "/v1/speech":
			var received map[string]any
			if err := json.NewDecoder(request.Body).Decode(&received); err != nil {
				return
			}
			requestReceived <- received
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
					"type":         "viseme",
					"request_id":   requestID,
					"start_sample": 0,
					"end_sample":   2,
					"viseme":       "AA",
				},
				{
					"type":          "speech.completed",
					"request_id":    requestID,
					"total_samples": 3,
				},
			}
			for _, event := range events {
				_ = json.NewEncoder(writer).Encode(event)
			}
		default:
			http.NotFound(writer, request)
		}
	}))
	defer server.Close()

	service, err := NewShellService(server.URL, emitter)
	if err != nil {
		t.Fatal(err)
	}
	defer service.close()

	result := service.Speak(SpeakOptions{
		Text:           "Hello.",
		VoiceProfileID: "mabel",
		Language:       "en",
	})
	if !result.Accepted {
		t.Fatalf("speak was not accepted: %+v", result)
	}
	emitter.waitFor(t, func(event capturedEvent) bool {
		status, ok := event.data.(SpeechStatusEvent)
		return event.name == eventSpeechStatus && ok && status.State == statusGenerating
	})

	received := <-requestReceived
	if received["voice_profile_id"] != "mabel" ||
		received["text"] != "Hello." ||
		received["language"] != "en" {
		t.Fatalf("unexpected speech request: %v", received)
	}
	if _, exists := received["stream"]; exists {
		t.Fatalf("default stream=false should be omitted: %v", received)
	}

	audioEvent := emitter.waitFor(t, func(event capturedEvent) bool {
		return event.name == eventSpeechAudio
	})
	audio, ok := audioEvent.data.(SpeechAudioEvent)
	if !ok {
		t.Fatalf("unexpected audio event type %T", audioEvent.data)
	}
	if audio.SampleRateHz != 32000 || audio.Channels != 1 ||
		audio.TotalSamples != 3 || audio.VisemeCount != 1 {
		t.Fatalf("unexpected audio metadata: %+v", audio)
	}
	wavBytes, err := base64.StdEncoding.DecodeString(audio.AudioBase64)
	if err != nil || len(wavBytes) <= 44 || string(wavBytes[:4]) != "RIFF" {
		t.Fatalf("audio event did not contain WAV data: err=%v", err)
	}
}

func TestSpeakRejectsUnavailableProfileWithoutSpeechRequest(t *testing.T) {
	emitter := newFakeEmitter()
	var speechCalls atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(writer http.ResponseWriter, request *http.Request) {
		switch request.URL.Path {
		case "/v1/voices":
			writeJSON(writer, http.StatusOK, envelope(http.StatusOK, map[string]any{
				"profiles": []map[string]string{
					{
						"id":            "mabel",
						"display_name":  "Mabel",
						"language":      "en",
						"model_version": "gpt-sovits-v2Pro-finetuned",
						"status":        "ready",
					},
				},
			}))
		case "/v1/speech":
			speechCalls.Add(1)
			http.Error(writer, "unexpected speech request", http.StatusInternalServerError)
		default:
			http.NotFound(writer, request)
		}
	}))
	defer server.Close()

	service, err := NewShellService(server.URL, emitter)
	if err != nil {
		t.Fatal(err)
	}
	defer service.close()

	result := service.Speak(SpeakOptions{
		Text:           "Hello.",
		VoiceProfileID: "preset",
	})
	if !result.Accepted {
		t.Fatalf("speak should accept the request for asynchronous validation: %+v", result)
	}
	statusEvent := emitter.waitFor(t, func(event capturedEvent) bool {
		status, ok := event.data.(SpeechStatusEvent)
		return event.name == eventSpeechStatus && ok && status.State == statusError
	})
	status := statusEvent.data.(SpeechStatusEvent)
	if status.Code != "PROFILE_UNAVAILABLE" {
		t.Fatalf("unexpected error code: %+v", status)
	}
	if speechCalls.Load() != 0 {
		t.Fatal("unavailable profile reached /v1/speech")
	}
	for _, event := range emitter.snapshot() {
		if event.name == eventSpeechAudio {
			t.Fatal("unavailable profile emitted audio")
		}
	}
}

func TestStopCancelsGeneratingSpeech(t *testing.T) {
	emitter := newFakeEmitter()
	speechStarted := make(chan struct{})
	var startOnce sync.Once
	server := httptest.NewServer(http.HandlerFunc(func(writer http.ResponseWriter, request *http.Request) {
		switch request.URL.Path {
		case "/v1/voices":
			writeJSON(writer, http.StatusOK, envelope(http.StatusOK, map[string]any{
				"profiles": []map[string]string{
					{
						"id":            "mabel",
						"display_name":  "Mabel",
						"language":      "en",
						"model_version": "gpt-sovits-v2Pro-finetuned",
						"status":        "ready",
					},
				},
			}))
		case "/v1/speech":
			// Drain the request body before waiting so the server can observe
			// client cancellation and return promptly when the test stops.
			_, _ = io.Copy(io.Discard, request.Body)
			startOnce.Do(func() { close(speechStarted) })
			<-request.Context().Done()
		default:
			http.NotFound(writer, request)
		}
	}))
	defer server.Close()

	service, err := NewShellService(server.URL, emitter)
	if err != nil {
		t.Fatal(err)
	}
	defer service.close()

	result := service.Speak(SpeakOptions{
		Text:           "Long message.",
		VoiceProfileID: "mabel",
	})
	if !result.Accepted {
		t.Fatalf("speak was not accepted: %+v", result)
	}
	select {
	case <-speechStarted:
	case <-time.After(3 * time.Second):
		t.Fatal("speech request did not reach the test server")
	}
	stop := service.Stop()
	if !stop.Stopped {
		t.Fatalf("expected active speech to be stoppable: %+v", stop)
	}
	statusEvent := emitter.waitFor(t, func(event capturedEvent) bool {
		status, ok := event.data.(SpeechStatusEvent)
		return event.name == eventSpeechStatus && ok && status.State == statusCancelled
	})
	if status := statusEvent.data.(SpeechStatusEvent); !strings.Contains(status.Message, "stopped") {
		t.Fatalf("unexpected cancellation message: %+v", status)
	}
}

func TestSpeakRejectsEmptyText(t *testing.T) {
	service, err := NewShellService("http://127.0.0.1:1", newFakeEmitter())
	if err != nil {
		t.Fatal(err)
	}
	result := service.Speak(SpeakOptions{
		Text:           "   ",
		VoiceProfileID: "mabel",
	})
	if result.Accepted || result.ErrorMessage == "" {
		t.Fatalf("expected empty text to be rejected: %+v", result)
	}
}
