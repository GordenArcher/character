package main

import (
	"bytes"
	"context"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/GordenArcher/character/desktop/bridge/client"
	"github.com/GordenArcher/character/desktop/bridge/config"
	"github.com/GordenArcher/character/desktop/bridge/contract"
	"github.com/GordenArcher/character/desktop/bridge/stream"
	"github.com/GordenArcher/character/desktop/bridge/wav"
)

const (
	defaultVoiceProfileID = "mabel"
	defaultLanguage       = "en"
	healthTimeout         = 10 * time.Second
	speechTimeout         = 3 * time.Minute
	outputFilePermission  = 0o600
)

func main() {
	if err := run(os.Args[1:], os.Stdout, os.Stderr); err != nil {
		fmt.Fprintln(os.Stderr, "MaeFemi bridge:", err)
		os.Exit(1)
	}
}

// Keep the CLI focused on verifying the bridge: the desktop shell imports the
// client package directly and supplies its own player and UI state.
func run(arguments []string, stdout io.Writer, stderr io.Writer) error {
	// Print usage before loading config so help and misuse stay fast and local.
	if len(arguments) == 0 {
		printUsage(stderr)
		return errors.New("command is required")
	}
	command := arguments[0]
	if command == "help" || command == "--help" || command == "-h" {
		printUsage(stdout)
		return nil
	}

	// Load local .env only after command validation so help works regardless of
	// configuration, while real commands share the desktop settings source.
	settings, err := config.Load()
	if err != nil {
		return err
	}

	switch command {
	case "health":
		return runHealth(arguments[1:], settings, stdout, stderr)
	case "voices":
		return runVoices(arguments[1:], settings, stdout, stderr)
	case "speak":
		return runSpeak(arguments[1:], settings, stdout, stderr)
	default:
		printUsage(stderr)
		return fmt.Errorf("unknown command %q", command)
	}
}

// Health and voice listing are quick metadata reads; keep their default
// timeout short so the desktop settings panel does not appear frozen.
func runHealth(
	arguments []string,
	settings config.Settings,
	stdout io.Writer,
	stderr io.Writer,
) error {
	flags := flag.NewFlagSet("health", flag.ContinueOnError)
	flags.SetOutput(stderr)
	serviceURL := flags.String("service-url", settings.ServiceURL, "voice service URL")
	timeout := flags.Duration("timeout", healthTimeout, "request timeout")
	if err := flags.Parse(arguments); err != nil {
		return err
	}
	// Reject stray positionals so a typo cannot be silently ignored.
	if flags.NArg() != 0 {
		return errors.New("health accepts no positional arguments")
	}

	// Use a per-command context so Ctrl+C can cancel a hung readiness probe.
	ctx, cancel, err := commandContext(*timeout)
	if err != nil {
		return err
	}
	defer cancel()
	voiceClient, err := client.New(client.Config{BaseURL: *serviceURL})
	if err != nil {
		return err
	}
	if _, err := voiceClient.Health(ctx); err != nil {
		// Health errors carry the typed service envelope; print them unchanged.
		return err
	}
	fmt.Fprintln(stdout, "Voice service is ready.")
	return nil
}

// Print one profile per line with no transcript or model path so command
// output stays safe to paste into support notes.
func runVoices(
	arguments []string,
	settings config.Settings,
	stdout io.Writer,
	stderr io.Writer,
) error {
	flags := flag.NewFlagSet("voices", flag.ContinueOnError)
	flags.SetOutput(stderr)
	serviceURL := flags.String("service-url", settings.ServiceURL, "voice service URL")
	timeout := flags.Duration("timeout", healthTimeout, "request timeout")
	if err := flags.Parse(arguments); err != nil {
		return err
	}
	// Reject stray positionals before creating a client or request context.
	if flags.NArg() != 0 {
		return errors.New("voices accepts no positional arguments")
	}

	ctx, cancel, err := commandContext(*timeout)
	if err != nil {
		return err
	}
	defer cancel()
	voiceClient, err := client.New(client.Config{BaseURL: *serviceURL})
	if err != nil {
		return err
	}
	profiles, err := voiceClient.VoiceProfiles(ctx)
	if err != nil {
		return err
	}
	for _, profile := range profiles {
		// Print raw status so unavailable or training profiles stay visible.
		fmt.Fprintf(
			stdout,
			"%s\t%s\t%s\t%s\t%s\n",
			profile.ID,
			profile.DisplayName,
			profile.Language,
			profile.ModelVersion,
			profile.Status,
		)
	}
	return nil
}

// The CLI streams and optionally exports WAV; the desktop shell will consume
// the same callbacks for live playback instead of buffering the whole phrase.
func runSpeak(
	arguments []string,
	settings config.Settings,
	stdout io.Writer,
	stderr io.Writer,
) error {
	flags := flag.NewFlagSet("speak", flag.ContinueOnError)
	flags.SetOutput(stderr)
	serviceURL := flags.String("service-url", settings.ServiceURL, "voice service URL")
	text := flags.String("text", "", "text to speak")
	voiceID := flags.String("voice", defaultVoiceProfileID, "voice profile ID")
	language := flags.String("language", defaultLanguage, "speech language")
	synthesisStream := flags.Bool(
		"stream",
		false,
		"use lower-latency GPT-SoVITS synthesis",
	)
	outputPath := flags.String("output", "", "optional WAV output path")
	timeout := flags.Duration("timeout", speechTimeout, "request timeout")
	if err := flags.Parse(arguments); err != nil {
		return err
	}
	// Validate local flags before starting a context or network request.
	if flags.NArg() != 0 {
		return errors.New("speak accepts flags only; pass text with --text")
	}
	if *text == "" {
		return errors.New("--text is required")
	}

	// The same context bounds header wait, model synthesis, and body streaming.
	ctx, cancel, err := commandContext(*timeout)
	if err != nil {
		return err
	}
	defer cancel()
	voiceClient, err := client.New(client.Config{BaseURL: *serviceURL})
	if err != nil {
		return err
	}

	var pcm bytes.Buffer
	var started stream.Started
	visemeCount := 0
	callbacks := stream.Callbacks{
		OnStarted: func(event stream.Started) error {
			// Save format for optional WAV output after the stream completes.
			started = event
			return nil
		},
		OnAudio: func(chunk stream.AudioChunk) error {
			// CLI buffers chunks for optional export; it never logs PCM bytes.
			_, err := pcm.Write(chunk.PCM16LE)
			return err
		},
		OnViseme: func(_ stream.VisemeCue) error {
			// Count cues so the bridge's future lip-sync path stays exercised.
			visemeCount++
			return nil
		},
	}
	completed, err := voiceClient.Synthesize(
		ctx,
		contract.SpeechRequest{
			VoiceProfileID: *voiceID,
			Text:           *text,
			Language:       *language,
			Stream:         *synthesisStream,
		},
		callbacks,
	)
	if err != nil {
		return err
	}

	if *outputPath != "" {
		// Only encode WAV after the full stream completes; a failed or truncated
		// response must never leave a playable-looking file behind.
		audio, err := wav.Encode(
			wav.Format{
				SampleRateHz: started.SampleRateHz,
				Channels:     started.Channels,
			},
			pcm.Bytes(),
		)
		if err != nil {
			return err
		}
		// Generated speech can be just as sensitive as the source recording,
		// so explicit file exports stay owner-readable only.
		if err := os.WriteFile(*outputPath, audio, outputFilePermission); err != nil {
			return fmt.Errorf("could not write speech output: %w", err)
		}
	}

	fmt.Fprintf(
		stdout,
		"Generated %d samples at %d Hz (%d channel(s)), %d viseme cue(s).\n",
		completed.TotalSamples,
		started.SampleRateHz,
		started.Channels,
		visemeCount,
	)
	if *outputPath != "" {
		fmt.Fprintf(stdout, "Saved %s\n", *outputPath)
	}
	return nil
}

// Tie cancellation to both the request timeout and OS interrupt so an in-flight
// generation stops promptly without leaving the worker mid-request.
func commandContext(timeout time.Duration) (context.Context, context.CancelFunc, error) {
	// A non-positive timeout would cancel before the request can be sent.
	if timeout <= 0 {
		return nil, nil, errors.New("timeout must be positive")
	}
	// Compose signal cancellation under the timeout so either Ctrl+C or the
	// deadline cancels the in-flight HTTP body read.
	signals, stopSignals := signal.NotifyContext(
		context.Background(),
		os.Interrupt,
		syscall.SIGTERM,
	)
	ctx, cancelTimeout := context.WithTimeout(signals, timeout)
	return ctx, func() {
		// Cancel both layers in reverse order to release timers and signal hooks.
		cancelTimeout()
		stopSignals()
	}, nil
}

func printUsage(writer io.Writer) {
	fmt.Fprintln(writer, "Usage:")
	fmt.Fprintln(writer, "  maefemi-bridge health [--service-url URL] [--timeout DURATION]")
	fmt.Fprintln(writer, "  maefemi-bridge voices [--service-url URL] [--timeout DURATION]")
	fmt.Fprintln(
		writer,
		"  maefemi-bridge speak --text TEXT [--voice ID] [--language LANG] [--stream] [--output FILE] [--timeout DURATION]",
	)
}
