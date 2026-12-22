package main

import (
	"embed"
	"io/fs"
	"log"

	"github.com/GordenArcher/character/desktop/bridge/config"
	"github.com/wailsapp/wails/v3/pkg/application"
)

//go:embed all:frontend
var frontendFiles embed.FS

func main() {
	if err := run(); err != nil {
		log.Fatal(err)
	}
}

// Keep Wails' native window setup separate from shell state; the service and
// bridge are injected so this file only owns macOS window configuration.
func run() error {
	settings, err := config.Load()
	if err != nil {
		return err
	}
	shellService, err := NewShellService(settings.ServiceURL, nil)
	if err != nil {
		return err
	}
	assets, err := fs.Sub(frontendFiles, "frontend")
	if err != nil {
		return err
	}

	app := application.New(application.Options{
		Name:        "MaeFemi",
		Description: "Local voice companion shell",
		Services: []application.Service{
			application.NewService(shellService),
		},
		Assets: application.AssetOptions{
			Handler:        application.BundledAssetFileServer(assets),
			DisableLogging: true,
		},
		Mac: application.MacOptions{
			ApplicationShouldTerminateAfterLastWindowClosed: true,
		},
		OnShutdown: shellService.close,
	})
	// Bind events only after the app exists; synthesis runs after the window
	// is shown, so the emitter is ready before any speech request starts.
	shellService.setEmitter(app.Event)

	// Audio arrives as a completed WAV after a user clicks Speak; allow the
	// WebView to play it without requiring a second user gesture.
	webviewPreferences := application.MacWebviewPreferences{}
	webviewPreferences.EnableAutoplayWithoutUserAction.Set(true)

	app.Window.NewWithOptions(application.WebviewWindowOptions{
		Name:      "main",
		Title:     "MaeFemi",
		Width:     440,
		Height:    610,
		MinWidth:  390,
		MinHeight: 520,
		Mac: application.MacWindow{
			TitleBar:                application.MacTitleBarHiddenInset,
			InvisibleTitleBarHeight: 38,
			WebviewPreferences:      webviewPreferences,
		},
		BackgroundColour: application.NewRGB(13, 17, 25),
		URL:              "/",
	})

	return app.Run()
}
