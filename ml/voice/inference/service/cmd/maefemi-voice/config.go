package main

import (
	"errors"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"time"

	"github.com/GordenArcher/godenv"
)

const (
	defaultPort       = 9881
	minimumPort       = 1024
	maximumPort       = 65535
	shutdownTimeout   = 5 * time.Second
	readHeaderTimeout = 5 * time.Second
)

type options struct {
	projectRoot string
	trainerRoot string
	pythonPath  string
	manifest    string
	config      string
	port        int
}

// Resolve local paths after loading the ignored .env file so shell settings
// and process-manager variables retain their intended precedence.
func parseOptions(arguments []string) (options, error) {
	currentDirectory, err := os.Getwd()
	if err != nil {
		return options{}, err
	}

	flags := flag.NewFlagSet("maefemi-voice", flag.ContinueOnError)
	projectRootFlag := flags.String(
		"project-root",
		"",
		"repository root containing the Python inference worker",
	)
	trainerRootFlag := flags.String(
		"trainer-root",
		"",
		"local GPT-SoVITS checkout",
	)
	pythonFlag := flags.String(
		"python",
		"",
		"Python executable from the trainer environment",
	)
	manifestFlag := flags.String(
		"manifest",
		"",
		"private GPT-SoVITS reference manifest",
	)
	configFlag := flags.String("config", "", "local GPT-SoVITS inference config")
	portFlag := flags.Int("port", defaultPort, "loopback HTTP port")
	if err := flags.Parse(arguments); err != nil {
		return options{}, err
	}
	if *portFlag < minimumPort || *portFlag > maximumPort {
		return options{}, fmt.Errorf(
			"port must be between %d and %d",
			minimumPort,
			maximumPort,
		)
	}

	projectRoot := *projectRootFlag
	if projectRoot == "" {
		projectRoot, err = findProjectRoot(currentDirectory)
		if err != nil {
			return options{}, err
		}
	}
	if err := loadProjectEnvironment(projectRoot); err != nil {
		return options{}, err
	}

	trainerRoot := *trainerRootFlag
	if trainerRoot == "" {
		trainerRoot = defaultTrainerRoot()
	}
	pythonPath := *pythonFlag
	if pythonPath == "" {
		pythonPath = godenv.Get(
			"MAEFEMI_PYTHON",
			defaultPythonPath(trainerRoot),
		)
	}
	manifestPath := *manifestFlag
	if manifestPath == "" {
		manifestPath = filepath.Join(
			projectRoot,
			"ml",
			"datasets",
			"processed",
			"mabel",
			"finetune_v2",
			"mabel.list",
		)
	}
	configPath := *configFlag
	if configPath == "" {
		configPath = filepath.Join(
			trainerRoot,
			"GPT_SoVITS",
			"configs",
			"mabel_tts_infer.yaml",
		)
	}

	return options{
		projectRoot: projectRoot,
		trainerRoot: trainerRoot,
		pythonPath:  pythonPath,
		manifest:    manifestPath,
		config:      configPath,
		port:        *portFlag,
	}, nil
}

func findProjectRoot(startDirectory string) (string, error) {
	current, err := filepath.Abs(startDirectory)
	if err != nil {
		return "", err
	}

	for {
		// The profile module is a stable marker even when a packaged checkout
		// does not contain Git metadata.
		marker := filepath.Join(
			current,
			"ml",
			"voice",
			"inference",
			"runtime",
			"profile.py",
		)
		if _, err := os.Stat(marker); err == nil {
			return current, nil
		}
		parent := filepath.Dir(current)
		if parent == current {
			return "", errors.New("could not locate the MaeFemi project root")
		}
		current = parent
	}
}

func loadProjectEnvironment(projectRoot string) error {
	envPath := filepath.Join(projectRoot, ".env")
	// godenv leaves process-manager variables intact and local paths stay in
	// this Git-ignored file.
	if _, err := os.Stat(envPath); errors.Is(err, os.ErrNotExist) {
		return nil
	} else if err != nil {
		return err
	}
	return godenv.Load(envPath)
}

// Prefer explicit app support paths while keeping each OS's normal data
// directory convention for later desktop packaging.
func defaultTrainerRoot() string {
	if configured := godenv.Get("MAEFEMI_GPT_SOVITS_HOME", ""); configured != "" {
		return configured
	}
	home, err := os.UserHomeDir()
	if err != nil {
		return ""
	}

	switch runtime.GOOS {
	case "darwin":
		return filepath.Join(
			home,
			"Library",
			"Application Support",
			"MaeFemi",
			"GPT-SoVITS",
		)
	case "windows":
		config, configErr := os.UserConfigDir()
		if configErr == nil {
			return filepath.Join(config, "MaeFemi", "GPT-SoVITS")
		}
	}
	if dataHome := godenv.Get("XDG_DATA_HOME", ""); dataHome != "" {
		return filepath.Join(dataHome, "maefemi", "GPT-SoVITS")
	}
	return filepath.Join(home, ".local", "share", "maefemi", "GPT-SoVITS")
}

func defaultPythonPath(trainerRoot string) string {
	if runtime.GOOS == "windows" {
		return filepath.Join(trainerRoot, ".venv", "Scripts", "python.exe")
	}
	return filepath.Join(trainerRoot, ".venv", "bin", "python")
}
