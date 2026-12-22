package worker

import (
	"bufio"
	"encoding/json"
	"errors"
	"io"
	"strings"
	"testing"
)

const requestID = "3a820d34-96a1-4633-93ea-e99d9d4db91a"

func TestStreamWritesRequestAndRelaysEventsUntilCompletion(t *testing.T) {
	inputReader, inputWriter := io.Pipe()
	outputReader, outputWriter := io.Pipe()
	client := newClient(inputWriter, outputReader)

	go func() {
		defer inputReader.Close()
		defer outputWriter.Close()
		requestLine, err := bufio.NewReader(inputReader).ReadString('\n')
		if err != nil {
			return
		}
		var got SpeechRequest
		if json.Unmarshal([]byte(requestLine), &got) != nil ||
			got.RequestID != requestID ||
			got.VoiceProfile != "mabel" {
			return
		}
		for _, eventType := range []string{
			"speech.started",
			"audio.chunk",
			"speech.completed",
		} {
			event, _ := json.Marshal(map[string]string{
				"type":       eventType,
				"request_id": requestID,
			})
			_, _ = outputWriter.Write(append(event, '\n'))
		}
	}()

	var events []string
	err := client.Stream(
		SpeechRequest{
			SchemaVersion: "1.0",
			RequestID:     requestID,
			VoiceProfile:  "mabel",
			Text:          "Hello.",
			Language:      "en",
			Stream:        true,
		},
		func(line []byte) error {
			events = append(events, strings.TrimSpace(string(line)))
			return nil
		},
	)
	if err != nil {
		t.Fatal(err)
	}
	if len(events) != 3 {
		t.Fatalf("expected 3 events, got %d", len(events))
	}
}

func TestStreamRejectsEventsForAnotherRequest(t *testing.T) {
	inputReader, inputWriter := io.Pipe()
	outputReader, outputWriter := io.Pipe()
	client := newClient(inputWriter, outputReader)

	go func() {
		defer inputReader.Close()
		defer outputWriter.Close()
		_, _ = bufio.NewReader(inputReader).ReadString('\n')
		event, _ := json.Marshal(map[string]string{
			"type":       "speech.completed",
			"request_id": "00000000-0000-4000-8000-000000000000",
		})
		_, _ = outputWriter.Write(append(event, '\n'))
	}()

	err := client.Stream(
		SpeechRequest{RequestID: requestID},
		func([]byte) error { return nil },
	)
	if !errors.Is(err, ErrUnavailable) {
		t.Fatalf("expected unavailable error, got %v", err)
	}
}

func TestStreamDrainsWorkerAfterClientWriteFailure(t *testing.T) {
	inputReader, inputWriter := io.Pipe()
	outputReader, outputWriter := io.Pipe()
	client := newClient(inputWriter, outputReader)
	terminalEventRead := make(chan struct{})

	go func() {
		defer inputReader.Close()
		defer outputWriter.Close()
		_, _ = bufio.NewReader(inputReader).ReadString('\n')
		for _, eventType := range []string{"audio.chunk", "speech.completed"} {
			event, _ := json.Marshal(map[string]string{
				"type":       eventType,
				"request_id": requestID,
			})
			_, _ = outputWriter.Write(append(event, '\n'))
		}
		close(terminalEventRead)
	}()

	err := client.Stream(
		SpeechRequest{RequestID: requestID},
		func([]byte) error { return io.ErrClosedPipe },
	)
	if !errors.Is(err, io.ErrClosedPipe) {
		t.Fatalf("expected downstream write error, got %v", err)
	}
	<-terminalEventRead
}
