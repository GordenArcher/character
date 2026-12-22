package main

import (
	"context"
	"errors"
	"flag"
	"log"
	"net"
	"net/http"
	"os"
	"os/signal"
	"strconv"
	"syscall"

	"github.com/GordenArcher/character/ml/voice/inference/service/internal/httpapi"
	"github.com/GordenArcher/character/ml/voice/inference/service/internal/worker"
)

const loopbackAddress = "127.0.0.1"

func main() {
	if err := run(); err != nil {
		log.Printf("MaeFemi voice service stopped: %v", err)
		os.Exit(1)
	}
}

// Keep the app-facing API in Go while using the trainer's supported Python
// runtime for inference. The child channel stays private to this process.
func run() error {
	config, err := parseOptions(os.Args[1:])
	if errors.Is(err, flag.ErrHelp) {
		return nil
	}
	if err != nil {
		return err
	}

	ctx, stop := signal.NotifyContext(
		context.Background(),
		os.Interrupt,
		syscall.SIGTERM,
	)
	defer stop()

	// Startup blocks until the worker confirms its fine-tuned profile is loaded.
	speechWorker, err := worker.Start(
		ctx,
		config.pythonPath,
		config.projectRoot,
		config.trainerRoot,
		config.manifest,
		config.config,
	)
	if err != nil {
		return errors.New(
			"could not start the local fine-tuned voice worker; check its private config and weights",
		)
	}
	defer speechWorker.Close()

	server := &http.Server{
		Addr:              net.JoinHostPort(loopbackAddress, strconv.Itoa(config.port)),
		Handler:           httpapi.NewHandler(speechWorker),
		ReadHeaderTimeout: readHeaderTimeout,
	}
	serverErrors := make(chan error, 1)
	go func() {
		serverErrors <- server.ListenAndServe()
	}()

	select {
	case <-ctx.Done():
		shutdownContext, cancel := context.WithTimeout(
			context.Background(),
			shutdownTimeout,
		)
		defer cancel()
		if err := server.Shutdown(shutdownContext); err != nil {
			return err
		}
		return nil
	case err := <-serverErrors:
		if errors.Is(err, http.ErrServerClosed) {
			return nil
		}
		return err
	}
}
