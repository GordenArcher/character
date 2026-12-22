package httpapi

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"regexp"
	"strings"
	"unicode/utf8"

	"github.com/GordenArcher/character/ml/voice/inference/service/internal/worker"
)

const (
	maxRequestBodyBytes    = 64 * 1024
	minRequestTextRunes    = 1
	maxRequestTextRunes    = 4000
	defaultRequestLanguage = "en"
)

var (
	requestIDPattern = regexp.MustCompile(
		`^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-8][0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}$`,
	)
	profileIDPattern = regexp.MustCompile(`^[a-zA-Z0-9_-]+$`)
)

type rawSpeechRequest struct {
	SchemaVersion string          `json:"schema_version"`
	RequestID     string          `json:"request_id"`
	VoiceProfile  string          `json:"voice_profile_id"`
	Text          string          `json:"text"`
	Language      json.RawMessage `json:"language"`
	Stream        json.RawMessage `json:"stream"`
}

// Keep strict JSON decoding separate from semantic checks so rejected text
// never appears in validation messages or logs.
func decodeSpeechRequest(
	writer http.ResponseWriter,
	request *http.Request,
) (worker.SpeechRequest, map[string][]string) {
	var raw rawSpeechRequest
	reader := http.MaxBytesReader(writer, request.Body, maxRequestBodyBytes)
	decoder := json.NewDecoder(reader)
	decoder.DisallowUnknownFields()

	if err := decoder.Decode(&raw); err != nil {
		return worker.SpeechRequest{}, map[string][]string{
			"request": {"Invalid request value."},
		}
	}
	var trailing any
	if err := decoder.Decode(&trailing); err != io.EOF {
		return worker.SpeechRequest{}, map[string][]string{
			"request": {"Invalid request value."},
		}
	}

	errors := make(map[string][]string)
	if raw.SchemaVersion != schemaVersion {
		errors["schema_version"] = []string{"Unsupported schema version."}
	}
	if !requestIDPattern.MatchString(raw.RequestID) {
		errors["request_id"] = []string{"A valid UUID is required."}
	}
	if !profileIDPattern.MatchString(raw.VoiceProfile) {
		errors["voice_profile_id"] = []string{"Invalid voice profile ID."}
	}
	textRunes := utf8.RuneCountInString(raw.Text)
	if strings.TrimSpace(raw.Text) == "" ||
		textRunes < minRequestTextRunes ||
		textRunes > maxRequestTextRunes {
		errors["text"] = []string{
			fmt.Sprintf(
				"Text must contain between %d and %d characters.",
				minRequestTextRunes,
				maxRequestTextRunes,
			),
		}
	}

	language := defaultRequestLanguage
	if len(raw.Language) > 0 {
		// RawMessage distinguishes an omitted optional field from explicit null.
		if bytes.Equal(bytes.TrimSpace(raw.Language), []byte("null")) {
			errors["language"] = []string{"Invalid language value."}
		} else if err := json.Unmarshal(raw.Language, &language); err != nil {
			errors["language"] = []string{"Invalid language value."}
		}
	}
	stream := false
	if len(raw.Stream) > 0 {
		// The contract default applies only when stream is absent, not null.
		if bytes.Equal(bytes.TrimSpace(raw.Stream), []byte("null")) {
			errors["stream"] = []string{"Invalid stream value."}
		} else if err := json.Unmarshal(raw.Stream, &stream); err != nil {
			errors["stream"] = []string{"Invalid stream value."}
		}
	}

	return worker.SpeechRequest{
		SchemaVersion: schemaVersion,
		RequestID:     raw.RequestID,
		VoiceProfile:  raw.VoiceProfile,
		Text:          raw.Text,
		Language:      language,
		Stream:        stream,
	}, errors
}
