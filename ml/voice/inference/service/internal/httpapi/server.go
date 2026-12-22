package httpapi

import (
	"net/http"

	"github.com/GordenArcher/character/ml/voice/inference/service/internal/worker"
)

const (
	profileID           = "mabel"
	profileDisplayName  = "Mabel"
	profileLanguage     = "en"
	profileModelVersion = "gpt-sovits-v2Pro-finetuned"
	schemaVersion       = "1.0"
	streamContentType   = "application/x-ndjson"
)

type SpeechWorker interface {
	Ready() bool
	Stream(worker.SpeechRequest, func([]byte) error) error
}

type Server struct {
	worker SpeechWorker
}

// Keep the app-facing API in Go so HTTP behavior and worker lifecycle stay in
// the same backend; Python remains a private model runtime.
func NewHandler(speechWorker SpeechWorker) http.Handler {
	server := &Server{worker: speechWorker}
	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", server.health)
	mux.HandleFunc("GET /v1/voices", server.voices)
	mux.HandleFunc("POST /v1/speech", server.speech)
	return mux
}

func (server *Server) health(writer http.ResponseWriter, _ *http.Request) {
	if !server.worker.Ready() {
		writeEnvelope(
			writer,
			http.StatusServiceUnavailable,
			"Voice inference is unavailable.",
			"VOICE_UNAVAILABLE",
			newRequestID(),
			nil,
			map[string][]string{"service": {"Inference worker is not ready."}},
		)
		return
	}

	writeEnvelope(
		writer,
		http.StatusOK,
		"Voice inference is ready.",
		"VOICE_READY",
		newRequestID(),
		map[string]bool{"ready": true},
		nil,
	)
}

func (server *Server) voices(writer http.ResponseWriter, _ *http.Request) {
	if !server.worker.Ready() {
		writeEnvelope(
			writer,
			http.StatusServiceUnavailable,
			"Voice profiles are unavailable.",
			"VOICE_UNAVAILABLE",
			newRequestID(),
			nil,
			map[string][]string{"service": {"Inference worker is not ready."}},
		)
		return
	}

	data := map[string]any{
		"profiles": []map[string]string{
			{
				"id":            profileID,
				"display_name":  profileDisplayName,
				"language":      profileLanguage,
				"model_version": profileModelVersion,
				"status":        "ready",
			},
		},
	}
	writeEnvelope(
		writer,
		http.StatusOK,
		"Available local voice profiles.",
		"VOICE_PROFILES_READY",
		newRequestID(),
		data,
		nil,
	)
}

func (server *Server) speech(writer http.ResponseWriter, request *http.Request) {
	speechRequest, errors := decodeSpeechRequest(writer, request)
	if len(errors) > 0 {
		writeEnvelope(
			writer,
			http.StatusUnprocessableEntity,
			"The request did not match the speech contract.",
			"INVALID_REQUEST",
			newRequestID(),
			nil,
			errors,
		)
		return
	}

	// A profile ID is an allowlist, not a model selector; never fall back to a
	// preset when the requested consented voice is not the active profile.
	if speechRequest.VoiceProfile != profileID {
		writeSpeechError(
			writer,
			http.StatusNotFound,
			speechRequest.RequestID,
			"PROFILE_UNAVAILABLE",
			"The requested voice profile is unavailable.",
			false,
		)
		return
	}
	if speechRequest.Language != profileLanguage {
		writeSpeechError(
			writer,
			http.StatusUnprocessableEntity,
			speechRequest.RequestID,
			"LANGUAGE_UNSUPPORTED",
			"The requested language is unavailable for this voice.",
			false,
		)
		return
	}
	if !server.worker.Ready() {
		writeEnvelope(
			writer,
			http.StatusServiceUnavailable,
			"Voice inference is unavailable.",
			"VOICE_UNAVAILABLE",
			speechRequest.RequestID,
			nil,
			map[string][]string{"service": {"Inference worker is not ready."}},
		)
		return
	}

	flusher, canFlush := writer.(http.Flusher)
	if !canFlush {
		writeEnvelope(
			writer,
			http.StatusInternalServerError,
			"Streaming is unavailable.",
			"STREAM_UNAVAILABLE",
			speechRequest.RequestID,
			nil,
			map[string][]string{"service": {"The server cannot flush stream events."}},
		)
		return
	}

	writer.Header().Set("Content-Type", streamContentType)
	writer.Header().Set("Cache-Control", "no-store")
	writer.Header().Set("X-Content-Type-Options", "nosniff")
	writer.WriteHeader(http.StatusOK)

	clientConnected := true
	err := server.worker.Stream(
		worker.SpeechRequest{
			SchemaVersion: schemaVersion,
			RequestID:     speechRequest.RequestID,
			VoiceProfile:  speechRequest.VoiceProfile,
			Text:          speechRequest.Text,
			Language:      speechRequest.Language,
			Stream:        speechRequest.Stream,
		},
		func(event []byte) error {
			// Keep draining the private worker if a client disconnects so the
			// next request cannot consume the tail of this response.
			if !clientConnected {
				return nil
			}
			if _, writeErr := writer.Write(event); writeErr != nil {
				clientConnected = false
				return nil
			}
			flusher.Flush()
			return nil
		},
	)
	if err != nil && clientConnected {
		writeStreamEvent(
			writer,
			map[string]any{
				"type":       "error",
				"request_id": speechRequest.RequestID,
				"code":       "INFERENCE_FAILED",
				"message":    "Speech generation failed.",
				"retryable":  true,
			},
		)
		flusher.Flush()
	}
}
