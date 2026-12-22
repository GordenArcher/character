package stream

import (
	"bufio"
	"bytes"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"

	"github.com/GordenArcher/character/desktop/bridge/contract"
)

const (
	pcmSampleWidthBytes  = 2
	minimumSampleRateHz  = 8000
	maximumSampleRateHz  = 96000
	monoChannelCount     = 1
	stereoChannelCount   = 2
	expectedEncodingName = "pcm_s16le"
	maxEventLineBytes    = 1024 * 1024
	initialScannerBytes  = 64 * 1024
)

var validVisemes = map[string]struct{}{
	"REST": {},
	"AA":   {},
	"E":    {},
	"I":    {},
	"O":    {},
	"U":    {},
	"FV":   {},
	"MBP":  {},
	"TH":   {},
	"L":    {},
	"WQ":   {},
}

type wireEvent struct {
	Type      string  `json:"type"`
	RequestID *string `json:"request_id"`
}

type startedWire struct {
	Type           string  `json:"type"`
	RequestID      *string `json:"request_id"`
	VoiceProfileID *string `json:"voice_profile_id"`
	SampleRateHz   *int    `json:"sample_rate_hz"`
	Channels       *int    `json:"channels"`
	Encoding       *string `json:"encoding"`
}

type audioChunkWire struct {
	Type              string  `json:"type"`
	RequestID         *string `json:"request_id"`
	Sequence          *int    `json:"sequence"`
	StartSample       *int    `json:"start_sample"`
	SamplesPerChannel *int    `json:"samples_per_channel"`
	AudioBase64       *string `json:"audio_base64"`
}

type visemeWire struct {
	Type        string   `json:"type"`
	RequestID   *string  `json:"request_id"`
	StartSample *int     `json:"start_sample"`
	EndSample   *int     `json:"end_sample"`
	Viseme      *string  `json:"viseme"`
	Confidence  *float64 `json:"confidence"`
}

type completedWire struct {
	Type         string  `json:"type"`
	RequestID    *string `json:"request_id"`
	TotalSamples *int    `json:"total_samples"`
}

type errorWire struct {
	Type      string  `json:"type"`
	RequestID *string `json:"request_id"`
	Code      *string `json:"code"`
	Message   *string `json:"message"`
	Retryable *bool   `json:"retryable"`
}

type decodeState struct {
	requestID         string
	voiceProfileID    string
	callbacks         Callbacks
	started           bool
	channels          int
	expectedSequence  int
	expectedStart     int
	totalAudioSamples int
}

// Decode reads NDJSON from one speech response and invokes callbacks only for
// validated events. The response body is untrusted input, so malformed PCM,
// skipped offsets, wrong request IDs, or missing completion fail explicitly.
func Decode(
	reader io.Reader,
	requestID string,
	voiceProfileID string,
	callbacks Callbacks,
) (Completed, error) {
	// State is created per response so separate requests never share sample
	// offsets or channel assumptions.
	state := &decodeState{
		requestID:      requestID,
		voiceProfileID: voiceProfileID,
		callbacks:      callbacks,
	}
	scanner := bufio.NewScanner(reader)
	// PCM chunks are base64 wrapped in JSON, so the default Scanner token limit
	// is too close to a single chunk once metadata grows.
	scanner.Buffer(make([]byte, initialScannerBytes), maxEventLineBytes)

	for scanner.Scan() {
		line := bytes.TrimSpace(scanner.Bytes())
		// Blank keep-alive lines carry no contract event; ignore them safely.
		if len(line) == 0 {
			continue
		}
		completed, terminal, err := state.decodeLine(line)
		if err != nil {
			// Protocol and callback failures stop reading immediately so the
			// caller can cancel playback without consuming later events.
			return Completed{}, err
		}
		if terminal {
			return completed, nil
		}
	}
	if err := scanner.Err(); err != nil {
		return Completed{}, fmt.Errorf("speech stream could not be read: %w", err)
	}
	// EOF is only valid after a terminal completion event; an early close must
	// surface as an error so the caller does not play a truncated response.
	return Completed{}, errors.New("speech stream ended before speech.completed")
}

func (state *decodeState) decodeLine(line []byte) (Completed, bool, error) {
	var header wireEvent
	if err := json.Unmarshal(line, &header); err != nil {
		return Completed{}, false, protocolError("invalid event JSON")
	}
	// Every event must belong to this request; interleaved responses from
	// another call must never advance this stream's timeline.
	if header.RequestID == nil || *header.RequestID != state.requestID {
		return Completed{}, false, protocolError("event request_id mismatch")
	}

	// Dispatch by type before strict decoding the payload so unknown fields or
	// event types cannot slip into the desktop runtime unnoticed.
	switch header.Type {
	case eventSpeechStarted:
		if err := state.decodeStarted(line); err != nil {
			return Completed{}, false, err
		}
	case eventAudioChunk:
		if err := state.decodeAudioChunk(line); err != nil {
			return Completed{}, false, err
		}
	case eventViseme:
		if err := state.decodeViseme(line); err != nil {
			return Completed{}, false, err
		}
	case eventSpeechCompleted:
		completed, err := state.decodeCompleted(line)
		if err != nil {
			return Completed{}, false, err
		}
		return completed, true, nil
	case eventError:
		// Error events are terminal just like completion; return the typed API
		// error instead of forwarding a partial stream.
		return Completed{}, false, state.decodeError(line)
	default:
		// Unknown types usually mean contract version drift; fail explicitly
		// rather than silently dropping an event the UI might depend on.
		return Completed{}, false, protocolError("unknown speech event")
	}
	return Completed{}, false, nil
}

func (state *decodeState) decodeStarted(line []byte) error {
	// A second start would silently reset the sample-rate or offset context.
	if state.started {
		return protocolError("duplicate speech.started event")
	}
	var event startedWire
	if err := decodeStrict(line, &event); err != nil {
		return err
	}
	// The echoed profile must match the requested voice because callbacks are
	// bound to one specific profile selection.
	if event.VoiceProfileID == nil || *event.VoiceProfileID != state.voiceProfileID {
		return protocolError("speech.started voice profile mismatch")
	}
	// Keep sample rate within contract bounds so the player never receives a
	// format it did not negotiate.
	if event.SampleRateHz == nil ||
		*event.SampleRateHz < minimumSampleRateHz ||
		*event.SampleRateHz > maximumSampleRateHz {
		return protocolError("speech.started sample rate is invalid")
	}
	// Channel count is needed for every later PCM byte-length check.
	if event.Channels == nil ||
		(*event.Channels != monoChannelCount && *event.Channels != stereoChannelCount) {
		return protocolError("speech.started channel count is invalid")
	}
	// Encoding is checked once here so chunk decoding can assume S16LE bytes.
	if event.Encoding == nil || *event.Encoding != expectedEncodingName {
		return protocolError("speech.started encoding is unsupported")
	}

	// Commit state only after every field validates; a malformed start must not
	// leave a half-initialized decoder.
	state.started = true
	state.channels = *event.Channels
	started := Started{
		RequestID:      state.requestID,
		VoiceProfileID: *event.VoiceProfileID,
		SampleRateHz:   *event.SampleRateHz,
		Channels:       state.channels,
		Encoding:       *event.Encoding,
	}
	if state.callbacks.OnStarted == nil {
		return nil
	}
	return state.callbacks.OnStarted(started)
}

func (state *decodeState) decodeAudioChunk(line []byte) error {
	// Offsets and channel count are undefined before start; reject early so
	// byte-length validation cannot use a zero channel count.
	if !state.started {
		return protocolError("audio.chunk arrived before speech.started")
	}
	var event audioChunkWire
	if err := decodeStrict(line, &event); err != nil {
		return err
	}
	// Contiguous sequence and start offsets keep the playback timeline ordered
	// and make future viseme alignment reliable.
	if event.Sequence == nil || *event.Sequence != state.expectedSequence {
		return protocolError("audio.chunk sequence is out of order")
	}
	if event.StartSample == nil || *event.StartSample != state.expectedStart {
		return protocolError("audio.chunk start_sample is out of order")
	}
	// Zero-sample chunks would make no playback progress and can mask missing
	// audio from a failed synthesizer.
	if event.SamplesPerChannel == nil || *event.SamplesPerChannel <= 0 {
		return protocolError("audio.chunk has an invalid sample count")
	}
	if event.AudioBase64 == nil {
		return protocolError("audio.chunk is missing audio data")
	}

	decoded, err := base64.StdEncoding.DecodeString(*event.AudioBase64)
	if err != nil {
		return protocolError("audio.chunk base64 is invalid")
	}
	expectedBytes := *event.SamplesPerChannel * state.channels * pcmSampleWidthBytes
	// Byte length validation catches channel or sample-count mismatches before
	// the desktop player receives misaligned PCM.
	if len(decoded) != expectedBytes {
		return protocolError("audio.chunk PCM length does not match sample count")
	}

	chunk := AudioChunk{
		RequestID:         state.requestID,
		Sequence:          *event.Sequence,
		StartSample:       *event.StartSample,
		SamplesPerChannel: *event.SamplesPerChannel,
		PCM16LE:           decoded,
	}
	if state.callbacks.OnAudio != nil {
		if err := state.callbacks.OnAudio(chunk); err != nil {
			return err
		}
	}
	// Advance offsets only after the callback accepts the chunk; a canceled
	// playback callback must abort rather than leave the stream count updated.
	state.expectedSequence++
	state.expectedStart += *event.SamplesPerChannel
	state.totalAudioSamples += *event.SamplesPerChannel
	return nil
}

func (state *decodeState) decodeViseme(line []byte) error {
	// Viseme timing is relative to the audio format announced by start.
	if !state.started {
		return protocolError("viseme arrived before speech.started")
	}
	var event visemeWire
	if err := decodeStrict(line, &event); err != nil {
		return err
	}
	// Require a non-empty, forward-moving sample range rather than allowing
	// zero-length mouth poses.
	if event.StartSample == nil || event.EndSample == nil ||
		*event.StartSample < 0 || *event.EndSample <= *event.StartSample {
		return protocolError("viseme sample range is invalid")
	}
	if event.Viseme == nil {
		return protocolError("viseme is missing its value")
	}
	// Only contract visemes may reach the animation runtime; unknown shapes map
	// to a silent failure otherwise.
	if _, valid := validVisemes[*event.Viseme]; !valid {
		return protocolError("viseme value is unsupported")
	}
	// Confidence is optional, but when present it must stay normalized.
	if event.Confidence != nil &&
		(*event.Confidence < 0 || *event.Confidence > 1) {
		return protocolError("viseme confidence is out of range")
	}

	cue := VisemeCue{
		RequestID:   state.requestID,
		StartSample: *event.StartSample,
		EndSample:   *event.EndSample,
		Viseme:      *event.Viseme,
		Confidence:  event.Confidence,
	}
	if state.callbacks.OnViseme == nil {
		return nil
	}
	return state.callbacks.OnViseme(cue)
}

func (state *decodeState) decodeCompleted(line []byte) (Completed, error) {
	// Completion before start means the stream omitted the audio format header.
	if !state.started {
		return Completed{}, protocolError("speech.completed arrived before speech.started")
	}
	var event completedWire
	if err := decodeStrict(line, &event); err != nil {
		return Completed{}, err
	}
	// The total must equal decoded sample offset to catch truncated chunks or a
	// false completion marker.
	if event.TotalSamples == nil ||
		*event.TotalSamples != state.totalAudioSamples {
		return Completed{}, protocolError("speech.completed total_samples mismatch")
	}

	completed := Completed{
		RequestID:    state.requestID,
		TotalSamples: *event.TotalSamples,
	}
	if state.callbacks.OnCompleted != nil {
		// Notify completion only after the consistency check passes so UI state
		// never marks a truncated response as finished.
		if err := state.callbacks.OnCompleted(completed); err != nil {
			return Completed{}, err
		}
	}
	return completed, nil
}

func (state *decodeState) decodeError(line []byte) error {
	var event errorWire
	if err := decodeStrict(line, &event); err != nil {
		return err
	}
	// Required fields prevent an empty error from hiding a failed synthesis.
	if event.Code == nil || *event.Code == "" ||
		event.Message == nil || *event.Message == "" ||
		event.Retryable == nil {
		return protocolError("error event is incomplete")
	}
	// Stream errors arrive after HTTP 200, so the HTTP status is not available
	// from the transport layer here; callers can still match on contract.APIError.
	return &contract.APIError{
		HTTPStatus: http.StatusOK,
		Code:       *event.Code,
		Message:    *event.Message,
		RequestID:  state.requestID,
		Retryable:  *event.Retryable,
	}
}

func decodeStrict(line []byte, target any) error {
	decoder := json.NewDecoder(bytes.NewReader(line))
	// Reject unknown fields so a contract version change cannot silently drop
	// fields that affect playback or future lip sync.
	decoder.DisallowUnknownFields()
	if err := decoder.Decode(target); err != nil {
		return protocolError("event does not match the speech contract")
	}
	var trailing any
	// Trailing tokens in one NDJSON line mean malformed framing, not a second
	// event, so fail before any callback runs.
	if err := decoder.Decode(&trailing); err != io.EOF {
		return protocolError("event contains trailing data")
	}
	return nil
}

func protocolError(message string) error {
	return fmt.Errorf("speech stream protocol error: %s", message)
}
