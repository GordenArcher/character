package worker

import (
	"bufio"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os/exec"
	"sync"
	"sync/atomic"
	"time"
)

const (
	maxWorkerEventBytes  = 1024 * 1024
	workerStopTimeout    = 2 * time.Second
	expectedProfileID    = "mabel"
	expectedModelVersion = "gpt-sovits-v2Pro-finetuned"
)

var ErrUnavailable = errors.New("local inference worker is unavailable")

type SpeechRequest struct {
	SchemaVersion string `json:"schema_version"`
	RequestID     string `json:"request_id"`
	VoiceProfile  string `json:"voice_profile_id"`
	Text          string `json:"text"`
	Language      string `json:"language"`
	Stream        bool   `json:"stream"`
}

type workerEvent struct {
	Type         string `json:"type"`
	RequestID    string `json:"request_id"`
	ProfileID    string `json:"profile_id"`
	ModelVersion string `json:"model_version"`
}

type Client struct {
	input   io.WriteCloser
	scanner *bufio.Scanner
	command *exec.Cmd
	ready   atomic.Bool
	alive   atomic.Bool
	mu      sync.Mutex
	done    chan struct{}
}

// Start owns the Python process for the service lifetime. Its stdout is a
// private JSONL channel, not another network API or an app-facing backend.
func Start(
	ctx context.Context,
	pythonPath string,
	projectRoot string,
	trainerRoot string,
	manifestPath string,
	configPath string,
) (*Client, error) {
	arguments := []string{
		"-u",
		"-m",
		"ml.voice.inference.worker.main",
		"--trainer-root",
		trainerRoot,
		"--manifest",
		manifestPath,
	}
	if configPath != "" {
		arguments = append(arguments, "--config", configPath)
	}

	command := exec.CommandContext(ctx, pythonPath, arguments...)
	command.Dir = projectRoot
	command.Stderr = io.Discard

	input, err := command.StdinPipe()
	if err != nil {
		return nil, ErrUnavailable
	}
	output, err := command.StdoutPipe()
	if err != nil {
		_ = input.Close()
		return nil, ErrUnavailable
	}
	if err := command.Start(); err != nil {
		_ = input.Close()
		return nil, ErrUnavailable
	}

	scanner := newScanner(output)
	if !scanner.Scan() {
		_ = command.Process.Kill()
		_ = command.Wait()
		return nil, ErrUnavailable
	}

	var ready workerEvent
	if err := json.Unmarshal(scanner.Bytes(), &ready); err != nil ||
		ready.Type != "worker.ready" ||
		ready.ProfileID != expectedProfileID ||
		ready.ModelVersion != expectedModelVersion {
		_ = command.Process.Kill()
		_ = command.Wait()
		return nil, ErrUnavailable
	}

	client := &Client{
		input:   input,
		scanner: scanner,
		command: command,
		done:    make(chan struct{}),
	}
	client.ready.Store(true)
	client.alive.Store(true)

	go func() {
		_ = command.Wait()
		client.alive.Store(false)
		close(client.done)
	}()

	return client, nil
}

// The chunk protocol is bounded, but its base64 lines exceed Scanner's default
// limit; keep a named cap so malformed workers cannot consume unbounded memory.
func newScanner(reader io.Reader) *bufio.Scanner {
	scanner := bufio.NewScanner(reader)
	// One PCM chunk is small, but leave headroom for future event metadata.
	scanner.Buffer(make([]byte, bufio.MaxScanTokenSize), maxWorkerEventBytes)
	return scanner
}

func (client *Client) Ready() bool {
	return client.ready.Load() && client.alive.Load()
}

// Stream serializes requests because GPT-SoVITS mutates its shared pipeline.
// Downstream disconnects are drained to the terminal event to keep IPC aligned.
func (client *Client) Stream(
	request SpeechRequest,
	send func([]byte) error,
) error {
	client.mu.Lock()
	defer client.mu.Unlock()

	if !client.Ready() {
		return ErrUnavailable
	}
	if err := json.NewEncoder(client.input).Encode(request); err != nil {
		client.alive.Store(false)
		return ErrUnavailable
	}

	var downstreamErr error
	for client.scanner.Scan() {
		line := append([]byte(nil), client.scanner.Bytes()...)
		var event workerEvent
		if err := json.Unmarshal(line, &event); err != nil {
			client.alive.Store(false)
			return ErrUnavailable
		}
		if event.RequestID != request.RequestID || !isSpeechEvent(event.Type) {
			client.alive.Store(false)
			return ErrUnavailable
		}

		if downstreamErr == nil {
			// Scanner strips the newline; restore it for the public NDJSON stream.
			downstreamErr = send(append(line, '\n'))
		}
		if event.Type == "speech.completed" || event.Type == "error" {
			return downstreamErr
		}
	}

	client.alive.Store(false)
	if err := client.scanner.Err(); err != nil {
		return fmt.Errorf("%w: %v", ErrUnavailable, err)
	}
	return ErrUnavailable
}

func isSpeechEvent(eventType string) bool {
	switch eventType {
	case "speech.started", "audio.chunk", "viseme", "speech.completed", "error":
		return true
	default:
		return false
	}
}

// Close stdin first so an idle worker can exit cleanly; force termination only
// when inference or shutdown has not completed within the grace period.
func (client *Client) Close() {
	client.ready.Store(false)
	if client.input != nil {
		_ = client.input.Close()
	}
	if client.command == nil {
		return
	}

	// The grace period lets the Python loop observe EOF after a completed utterance.
	select {
	case <-client.done:
	case <-time.After(workerStopTimeout):
		_ = client.command.Process.Kill()
		<-client.done
	}
}

func newClient(input io.WriteCloser, output io.Reader) *Client {
	client := &Client{
		input:   input,
		scanner: newScanner(output),
		done:    make(chan struct{}),
	}
	client.ready.Store(true)
	client.alive.Store(true)
	return client
}
