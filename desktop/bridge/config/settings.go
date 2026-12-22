package config

import (
	"errors"
	"net/url"
	"os"
	"path/filepath"
	"strings"

	"github.com/GordenArcher/godenv"
)

const (
	serviceURLEnvironmentKey = "MAEFEMI_VOICE_URL"
	defaultServiceURL        = "http://127.0.0.1:9881"
	environmentFileName      = ".env"
)

type Settings struct {
	ServiceURL string
}

// Load reads the nearest ignored .env file with godenv, then resolves the
// local voice endpoint. Missing .env is normal; malformed values fail early
// instead of sending speech requests to an unintended host.
func Load() (Settings, error) {
	currentDirectory, err := os.Getwd()
	if err != nil {
		return Settings{}, err
	}
	// Search upward from the module or CLI directory so one repo-root .env
	// serves every desktop command.
	envPath, found, err := findEnvironmentFile(currentDirectory)
	if err != nil {
		return Settings{}, err
	}
	if found {
		// godenv.Load preserves exported variables, so process-manager settings
		// keep precedence over the ignored local file.
		if err := godenv.Load(envPath); err != nil {
			return Settings{}, errors.New("could not load the local .env file")
		}
	}
	// Validate before client construction so a bad value fails with a clear
	// configuration error rather than an invalid request URL later.
	return parseSettings(
		godenv.Get(serviceURLEnvironmentKey, defaultServiceURL),
	)
}

func parseSettings(rawServiceURL string) (Settings, error) {
	serviceURL := strings.TrimSpace(rawServiceURL)
	// Reject an explicitly blank variable; only an absent variable should use
	// the loopback default supplied by godenv.Get above.
	if serviceURL == "" {
		return Settings{}, errors.New("voice service URL must not be empty")
	}
	parsed, err := url.Parse(serviceURL)
	// Endpoint paths are concatenated below, which requires an absolute HTTP(S)
	// origin and a host.
	if err != nil ||
		(parsed.Scheme != "http" && parsed.Scheme != "https") ||
		parsed.Host == "" {
		return Settings{}, errors.New(
			"voice service URL must be an absolute http or https URL",
		)
	}
	return Settings{
		// Normalize trailing slashes so endpoint joins cannot produce //health.
		ServiceURL: strings.TrimRight(serviceURL, "/"),
	}, nil
}

func findEnvironmentFile(startDirectory string) (string, bool, error) {
	current, err := filepath.Abs(startDirectory)
	// Absolutize the start path so the parent walk and comparison behave the
	// same for relative CLI invocations.
	if err != nil {
		return "", false, err
	}
	for {
		candidate := filepath.Join(current, environmentFileName)
		info, statErr := os.Stat(candidate)
		if statErr == nil {
			// Surface directory collisions instead of trying to parse a folder.
			if info.IsDir() {
				return "", false, errors.New(".env path is a directory")
			}
			// The nearest .env wins, matching how desktop tools override parent
			// workspace settings.
			return candidate, true, nil
		}
		// Permission or I/O errors must not silently become the default URL.
		if !errors.Is(statErr, os.ErrNotExist) {
			return "", false, statErr
		}
		parent := filepath.Dir(current)
		// Stop at the filesystem root to avoid looping forever.
		if parent == current {
			return "", false, nil
		}
		current = parent
	}
}
