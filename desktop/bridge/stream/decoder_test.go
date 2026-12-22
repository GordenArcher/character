package stream_test

import (
	"encoding/base64"
	"encoding/json"
	"errors"
	"strings"
	"testing"

	"github.com/GordenArcher/character/desktop/bridge/contract"
	"github.com/GordenArcher/character/desktop/bridge/stream"
)

const (
	testRequestID = "3a820d34-96a1-4633-93ea-e99d9d4db91a"
	testProfileID = "mabel"
)

func eventLine(t *testing.T, event map[string]any) string {
	t.Helper()
	encoded, err := json.Marshal(event)
	if err != nil {
		t.Fatal(err)
	}
	return string(encoded) + "\n"
}

func startedEvent() map[string]any {
	return map[string]any{
		"type":             "speech.started",
		"request_id":       testRequestID,
		"voice_profile_id": testProfileID,
		"sample_rate_hz":   32000,
		"channels":         1,
		"encoding":         "pcm_s16le",
	}
}

func audioEvent(sequence int, startSample int, samples int, pcm []byte) map[string]any {
	return map[string]any{
		"type":                "audio.chunk",
		"request_id":          testRequestID,
		"sequence":            sequence,
		"start_sample":        startSample,
		"samples_per_channel": samples,
		"audio_base64":        base64.StdEncoding.EncodeToString(pcm),
	}
}

func completedEvent(totalSamples int) map[string]any {
	return map[string]any{
		"type":          "speech.completed",
		"request_id":    testRequestID,
		"total_samples": totalSamples,
	}
}

func TestDecodeDeliversValidatedAudioAndVisemes(t *testing.T) {
	var document strings.Builder
	document.WriteString(eventLine(t, startedEvent()))
	document.WriteString(eventLine(t, audioEvent(0, 0, 2, []byte{1, 0, 2, 0})))
	document.WriteString(eventLine(t, map[string]any{
		"type":         "viseme",
		"request_id":   testRequestID,
		"start_sample": 0,
		"end_sample":   2,
		"viseme":       "AA",
		"confidence":   0.8,
	}))
	document.WriteString(eventLine(t, audioEvent(1, 2, 1, []byte{3, 0})))
	document.WriteString(eventLine(t, completedEvent(3)))

	var started stream.Started
	var chunks []stream.AudioChunk
	var visemes []stream.VisemeCue
	completed, err := stream.Decode(
		strings.NewReader(document.String()),
		testRequestID,
		testProfileID,
		stream.Callbacks{
			OnStarted: func(event stream.Started) error {
				started = event
				return nil
			},
			OnAudio: func(chunk stream.AudioChunk) error {
				chunks = append(chunks, chunk)
				return nil
			},
			OnViseme: func(cue stream.VisemeCue) error {
				visemes = append(visemes, cue)
				return nil
			},
		},
	)
	if err != nil {
		t.Fatal(err)
	}
	if started.SampleRateHz != 32000 || started.Channels != 1 {
		t.Fatalf("unexpected started format: %+v", started)
	}
	if len(chunks) != 2 || len(visemes) != 1 {
		t.Fatalf("unexpected callbacks: chunks=%d visemes=%d", len(chunks), len(visemes))
	}
	if string(chunks[0].PCM16LE)+string(chunks[1].PCM16LE) != string([]byte{1, 0, 2, 0, 3, 0}) {
		t.Fatalf("PCM chunks did not reconstruct the expected stream")
	}
	if chunks[1].StartSample != 2 || chunks[1].Sequence != 1 {
		t.Fatalf("unexpected second chunk offsets: %+v", chunks[1])
	}
	if visemes[0].Confidence == nil || *visemes[0].Confidence != 0.8 {
		t.Fatalf("viseme confidence did not survive decoding")
	}
	if completed.TotalSamples != 3 || completed.RequestID != testRequestID {
		t.Fatalf("unexpected completion: %+v", completed)
	}
}

func TestDecodeRejectsProtocolViolations(t *testing.T) {
	cases := []struct {
		name     string
		document string
		contains string
	}{
		{
			name: "audio before started",
			document: eventLine(t, audioEvent(0, 0, 1, []byte{1, 0})) +
				eventLine(t, completedEvent(1)),
			contains: "before speech.started",
		},
		{
			name: "request ID mismatch",
			document: eventLine(t, map[string]any{
				"type":             "speech.started",
				"request_id":       "00000000-0000-4000-8000-000000000000",
				"voice_profile_id": testProfileID,
				"sample_rate_hz":   32000,
				"channels":         1,
				"encoding":         "pcm_s16le",
			}),
			contains: "request_id mismatch",
		},
		{
			name: "sequence gap",
			document: eventLine(t, startedEvent()) +
				eventLine(t, audioEvent(0, 0, 1, []byte{1, 0})) +
				eventLine(t, audioEvent(2, 1, 1, []byte{2, 0})) +
				eventLine(t, completedEvent(2)),
			contains: "sequence is out of order",
		},
		{
			name: "start offset mismatch",
			document: eventLine(t, startedEvent()) +
				eventLine(t, audioEvent(0, 0, 1, []byte{1, 0})) +
				eventLine(t, audioEvent(1, 3, 1, []byte{2, 0})) +
				eventLine(t, completedEvent(2)),
			contains: "start_sample is out of order",
		},
		{
			name: "PCM length mismatch",
			document: eventLine(t, startedEvent()) +
				eventLine(t, audioEvent(0, 0, 2, []byte{1, 0})) +
				eventLine(t, completedEvent(2)),
			contains: "PCM length",
		},
		{
			name: "early EOF",
			document: eventLine(t, startedEvent()) +
				eventLine(t, audioEvent(0, 0, 1, []byte{1, 0})),
			contains: "before speech.completed",
		},
		{
			name: "completion total mismatch",
			document: eventLine(t, startedEvent()) +
				eventLine(t, audioEvent(0, 0, 1, []byte{1, 0})) +
				eventLine(t, completedEvent(2)),
			contains: "total_samples mismatch",
		},
		{
			name: "unknown event type",
			document: eventLine(t, map[string]any{
				"type":       "unknown",
				"request_id": testRequestID,
			}),
			contains: "unknown speech event",
		},
		{
			name: "unknown field",
			document: eventLine(t, startedEvent()) +
				eventLine(t, audioEvent(0, 0, 1, []byte{1, 0})) +
				eventLine(t, map[string]any{
					"type":          "speech.completed",
					"request_id":    testRequestID,
					"total_samples": 1,
					"extra":         true,
				}),
			contains: "does not match the speech contract",
		},
	}

	for _, testCase := range cases {
		t.Run(testCase.name, func(t *testing.T) {
			_, err := stream.Decode(
				strings.NewReader(testCase.document),
				testRequestID,
				testProfileID,
				stream.Callbacks{},
			)
			if err == nil || !strings.Contains(err.Error(), testCase.contains) {
				t.Fatalf("expected error containing %q, got %v", testCase.contains, err)
			}
		})
	}
}

func TestDecodeReturnsStreamErrorEvent(t *testing.T) {
	document := eventLine(t, startedEvent()) +
		eventLine(t, map[string]any{
			"type":       "error",
			"request_id": testRequestID,
			"code":       "INFERENCE_FAILED",
			"message":    "Speech generation failed.",
			"retryable":  true,
		})
	_, err := stream.Decode(
		strings.NewReader(document),
		testRequestID,
		testProfileID,
		stream.Callbacks{},
	)
	var apiError *contract.APIError
	if !errors.As(err, &apiError) ||
		apiError.Code != "INFERENCE_FAILED" ||
		!apiError.Retryable {
		t.Fatalf("expected retryable API error, got %v", err)
	}
}

func TestDecodeStopsWhenCallbackFails(t *testing.T) {
	document := eventLine(t, startedEvent()) +
		eventLine(t, audioEvent(0, 0, 1, []byte{1, 0})) +
		eventLine(t, completedEvent(1))
	callbackError := errors.New("barge in")
	calledCompleted := false
	_, err := stream.Decode(
		strings.NewReader(document),
		testRequestID,
		testProfileID,
		stream.Callbacks{
			OnAudio: func(stream.AudioChunk) error {
				return callbackError
			},
			OnCompleted: func(stream.Completed) error {
				calledCompleted = true
				return nil
			},
		},
	)
	if !errors.Is(err, callbackError) {
		t.Fatalf("expected callback error, got %v", err)
	}
	if calledCompleted {
		t.Fatal("decoder continued after callback failure")
	}
}
