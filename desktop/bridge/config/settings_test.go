package config

import (
	"os"
	"path/filepath"
	"testing"
)

func TestParseSettingsValidatesAndNormalizesURL(t *testing.T) {
	settings, err := parseSettings("http://127.0.0.1:9881/")
	if err != nil {
		t.Fatal(err)
	}
	if settings.ServiceURL != "http://127.0.0.1:9881" {
		t.Fatalf("unexpected normalized URL %q", settings.ServiceURL)
	}

	for _, invalid := range []string{"", "127.0.0.1:9881", "ftp://127.0.0.1:9881"} {
		if _, err := parseSettings(invalid); err == nil {
			t.Fatalf("expected invalid URL %q to fail", invalid)
		}
	}
}

func TestFindEnvironmentFileWalksToRepositoryRoot(t *testing.T) {
	root := t.TempDir()
	nested := filepath.Join(root, "desktop", "bridge")
	if err := os.MkdirAll(nested, 0o755); err != nil {
		t.Fatal(err)
	}
	envPath := filepath.Join(root, ".env")
	if err := os.WriteFile(envPath, []byte("MAEFEMI_VOICE_URL=http://127.0.0.1:9881\n"), 0o600); err != nil {
		t.Fatal(err)
	}

	foundPath, found, err := findEnvironmentFile(nested)
	if err != nil {
		t.Fatal(err)
	}
	if !found || foundPath != envPath {
		t.Fatalf("expected %q, got %q (found=%t)", envPath, foundPath, found)
	}
}

func TestFindEnvironmentFileReturnsMissingWhenAbsent(t *testing.T) {
	root := t.TempDir()
	_, found, err := findEnvironmentFile(root)
	if err != nil {
		t.Fatal(err)
	}
	if found {
		t.Fatal("unexpected .env discovery outside the repository")
	}
}
