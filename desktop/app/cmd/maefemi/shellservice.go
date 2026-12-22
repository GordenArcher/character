package main

import (
	"bytes"
	"context"
	"encoding/base64"
	"errors"
	"strings"
	"sync"
	"time"

	"github.com/GordenArcher/character/desktop/bridge/client"
	"github.com/GordenArcher/character/desktop/bridge/contract"
	"github.com/GordenArcher/character/desktop/bridge/stream"
	"github.com/GordenArcher/character/desktop/bridge/wav"
)

const (
	defaultLanguage   = "en"
	metadataTimeout   = 5 * time.Second
	speechTimeout     = 3 * time.Minute
	wavMimeType       = "audio/wav"
	eventSpeechStatus = "speech.status"
	eventSpeechAudio  = "speech.audio"
	statusGenerating  = "generating"
	statusError       = "error"
	statusCancelled   = "cancelled"
)

// EventEmitter decouples the shell service from Wails so tests can capture
// emitted events without starting a native WebView window.
type EventEmitter interface {
	Emit(name string, data ...any) bool
}

type ProfileView struct {
	ID           string `json:"id"`
	DisplayName  string `json:"displayName"`
	Language     string `json:"language"`
	ModelVersion string `json:"modelVersion"`
	Status       string `json:"status"`
}

type ShellSnapshot struct {
	ServiceURL   string        `json:"serviceUrl"`
	Reachable    bool          `json:"reachable"`
	Profiles     []ProfileView `json:"profiles"`
	ErrorCode    string        `json:"errorCode,omitempty"`
	ErrorMessage string        `json:"errorMessage,omitempty"`
}

type SpeakOptions struct {
	Text           string `json:"text"`
	VoiceProfileID string `json:"voiceProfileId"`
	Language       string `json:"language"`
	Stream         bool   `json:"stream"`
}

type SpeakResult struct {
	Accepted     bool   `json:"accepted"`
	ErrorMessage string `json:"errorMessage,omitempty"`
}

type StopResult struct {
	Stopped bool `json:"stopped"`
}

type SpeechStatusEvent struct {
	State     string `json:"state"`
	Message   string `json:"message,omitempty"`
	Code      string `json:"code,omitempty"`
	Retryable bool   `json:"retryable,omitempty"`
}

// SpeechAudioEvent keeps generated audio in memory only long enough for the
// WebView to decode it; the shell does not write private speech to disk.
type SpeechAudioEvent struct {
	AudioBase64  string `json:"audioBase64"`
	MimeType     string `json:"mimeType"`
	SampleRateHz int    `json:"sampleRateHz"`
	Channels     int    `json:"channels"`
	TotalSamples int    `json:"totalSamples"`
	VisemeCount  int    `json:"visemeCount"`
}

type ShellService struct {
	voiceClient *client.Client
	serviceURL  string
	emitter     EventEmitter

	mu           sync.Mutex
	activeCancel context.CancelFunc
	activeRunID  uint64
	nextRunID    uint64
	closing      bool
	waitGroup    sync.WaitGroup
}

func NewShellService(
	serviceURL string,
	emitter EventEmitter,
) (*ShellService, error) {
	voiceClient, err := client.New(client.Config{BaseURL: serviceURL})
	if err != nil {
		return nil, err
	}
	return &ShellService{
		voiceClient: voiceClient,
		serviceURL:  serviceURL,
		emitter:     emitter,
	}, nil
}

func (service *ShellService) setEmitter(emitter EventEmitter) {
	service.mu.Lock()
	service.emitter = emitter
	service.mu.Unlock()
}

// GetSnapshot refreshes readiness and profile metadata for the shell UI. The
// context timeout keeps a stopped voice service from freezing window controls.
func (service *ShellService) GetSnapshot() ShellSnapshot {
	ctx, cancel := context.WithTimeout(context.Background(), metadataTimeout)
	defer cancel()

	snapshot := ShellSnapshot{
		ServiceURL: service.serviceURL,
		Profiles:   []ProfileView{},
	}
	if _, err := service.voiceClient.Health(ctx); err != nil {
		snapshot.ErrorCode, snapshot.ErrorMessage, _ = errorDetails(err)
		return snapshot
	}
	snapshot.Reachable = true
	profiles, err := service.voiceClient.VoiceProfiles(ctx)
	if err != nil {
		snapshot.ErrorCode, snapshot.ErrorMessage, _ = errorDetails(err)
		return snapshot
	}
	// Copy only display-safe metadata; prompts, paths and transcripts stay in
	// the private Python worker and never cross the WebView bridge.
	for _, profile := range profiles {
		snapshot.Profiles = append(snapshot.Profiles, ProfileView{
			ID:           profile.ID,
			DisplayName:  profile.DisplayName,
			Language:     profile.Language,
			ModelVersion: profile.ModelVersion,
			Status:       profile.Status,
		})
	}
	return snapshot
}

// Speak starts synthesis on a background goroutine and returns immediately so
// the Wails call does not block the WebView while the local model runs.
func (service *ShellService) Speak(options SpeakOptions) SpeakResult {
	if strings.TrimSpace(options.Text) == "" {
		return SpeakResult{ErrorMessage: "Enter text to speak."}
	}
	if strings.TrimSpace(options.VoiceProfileID) == "" {
		return SpeakResult{ErrorMessage: "Select a voice profile."}
	}
	language := strings.TrimSpace(options.Language)
	if language == "" {
		language = defaultLanguage
	}
	options.Language = language

	service.mu.Lock()
	if service.closing {
		service.mu.Unlock()
		return SpeakResult{ErrorMessage: "The app is shutting down."}
	}
	// Starting a new utterance cancels the previous generation, matching the
	// shell's barge-in behavior and keeping the voice worker serialized.
	if service.activeCancel != nil {
		service.activeCancel()
	}
	service.nextRunID++
	runID := service.nextRunID
	ctx, cancel := context.WithTimeout(context.Background(), speechTimeout)
	service.activeCancel = cancel
	service.activeRunID = runID
	service.waitGroup.Add(1)
	service.mu.Unlock()

	service.emitForRun(runID, eventSpeechStatus, SpeechStatusEvent{
		State:   statusGenerating,
		Message: "Generating speech...",
	})
	go func() {
		defer service.waitGroup.Done()
		defer service.finishRun(runID)
		service.synthesize(ctx, runID, options)
	}()
	return SpeakResult{Accepted: true}
}

// Stop cancels the active synthesis. Playback lives in the WebView, so the
// frontend pauses its audio element separately when the user presses stop.
func (service *ShellService) Stop() StopResult {
	service.mu.Lock()
	active := service.activeRunID != 0
	cancel := service.activeCancel
	service.mu.Unlock()
	if !active || cancel == nil {
		return StopResult{}
	}
	cancel()
	return StopResult{Stopped: true}
}

// Close cancels work before Wails tears down the event transport and waits for
// the background goroutines so shutdown cannot emit into a dead window.
func (service *ShellService) close() {
	service.mu.Lock()
	if service.closing {
		service.mu.Unlock()
		return
	}
	service.closing = true
	cancel := service.activeCancel
	service.mu.Unlock()
	if cancel != nil {
		cancel()
	}
	service.waitGroup.Wait()
}

func (service *ShellService) synthesize(
	ctx context.Context,
	runID uint64,
	options SpeakOptions,
) {
	profile, err := service.voiceClient.SelectVoice(ctx, options.VoiceProfileID)
	if err != nil {
		service.emitSynthesisError(ctx, runID, err)
		return
	}

	var pcm bytes.Buffer
	var started stream.Started
	visemeCount := 0
	completed, err := service.voiceClient.Synthesize(
		ctx,
		contract.SpeechRequest{
			VoiceProfileID: profile.ID,
			Text:           options.Text,
			Language:       options.Language,
			Stream:         options.Stream,
		},
		stream.Callbacks{
			OnStarted: func(event stream.Started) error {
				// Keep the negotiated format for WAV wrapping after completion.
				started = event
				return nil
			},
			OnAudio: func(chunk stream.AudioChunk) error {
				_, writeErr := pcm.Write(chunk.PCM16LE)
				return writeErr
			},
			OnViseme: func(_ stream.VisemeCue) error {
				// Future lip-sync runtime consumes the same callback stream.
				visemeCount++
				return nil
			},
		},
	)
	if err != nil {
		service.emitSynthesisError(ctx, runID, err)
		return
	}

	audio, err := wav.Encode(
		wav.Format{
			SampleRateHz: started.SampleRateHz,
			Channels:     started.Channels,
		},
		pcm.Bytes(),
	)
	if err != nil {
		service.emitForRun(runID, eventSpeechStatus, SpeechStatusEvent{
			State:   statusError,
			Message: "Could not prepare generated audio.",
			Code:    "AUDIO_ENCODE_FAILED",
		})
		return
	}
	service.emitForRun(runID, eventSpeechAudio, SpeechAudioEvent{
		AudioBase64:  base64.StdEncoding.EncodeToString(audio),
		MimeType:     wavMimeType,
		SampleRateHz: started.SampleRateHz,
		Channels:     started.Channels,
		TotalSamples: completed.TotalSamples,
		VisemeCount:  visemeCount,
	})
}

func (service *ShellService) emitSynthesisError(
	ctx context.Context,
	runID uint64,
	err error,
) {
	if errors.Is(err, context.Canceled) {
		service.emitForRun(runID, eventSpeechStatus, SpeechStatusEvent{
			State:   statusCancelled,
			Message: "Speech stopped.",
		})
		return
	}
	if errors.Is(err, context.DeadlineExceeded) {
		service.emitForRun(runID, eventSpeechStatus, SpeechStatusEvent{
			State:     statusError,
			Message:   "Speech generation timed out.",
			Code:      "SPEECH_TIMEOUT",
			Retryable: true,
		})
		return
	}
	code, message, retryable := errorDetails(err)
	service.emitForRun(runID, eventSpeechStatus, SpeechStatusEvent{
		State:     statusError,
		Message:   message,
		Code:      code,
		Retryable: retryable,
	})
}

// finishRun clears only the active run so a canceled older request cannot
// wipe the cancellation handle of a newer utterance.
func (service *ShellService) finishRun(runID uint64) {
	service.mu.Lock()
	if service.activeRunID == runID {
		if service.activeCancel != nil {
			service.activeCancel()
		}
		service.activeCancel = nil
		service.activeRunID = 0
	}
	service.mu.Unlock()
}

// emitForRun suppresses late events from an old synthesis after a new Speak
// call has taken ownership of the UI state.
func (service *ShellService) emitForRun(
	runID uint64,
	name string,
	payload any,
) {
	service.mu.Lock()
	active := service.activeRunID == runID
	emitter := service.emitter
	service.mu.Unlock()
	if !active || emitter == nil {
		return
	}
	emitter.Emit(name, payload)
}

func errorDetails(err error) (string, string, bool) {
	var apiError *contract.APIError
	if errors.As(err, &apiError) {
		message := apiError.Message
		if message == "" {
			message = "Voice service request failed."
		}
		code := apiError.Code
		if code == "" {
			code = "VOICE_SERVICE_ERROR"
		}
		return code, message, apiError.Retryable
	}
	// Transport errors can include local paths in wrapped text; show a stable
	// user-facing message while keeping technical details out of the WebView.
	return "SERVICE_UNAVAILABLE", "Could not reach the local voice service.", true
}
