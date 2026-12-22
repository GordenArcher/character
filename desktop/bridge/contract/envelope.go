package contract

import (
	"encoding/json"
	"fmt"
)

const SchemaVersion = "1.0"

// Envelope is the shared API response shape. Data and Errors stay optional so
// the decoder can enforce the success/error split without null placeholders.
type Envelope struct {
	Status     string              `json:"status"`
	HTTPStatus int                 `json:"http_status"`
	Message    string              `json:"message"`
	Data       json.RawMessage     `json:"data,omitempty"`
	Errors     map[string][]string `json:"errors,omitempty"`
	Code       string              `json:"code"`
	RequestID  string              `json:"request_id"`
	Meta       map[string]any      `json:"meta"`
}

// APIError is shared by non-2xx responses and stream error events. Retryable
// comes from stream errors; transport failures stay wrapped context errors.
type APIError struct {
	HTTPStatus int
	Code       string
	Message    string
	RequestID  string
	Errors     map[string][]string
	Retryable  bool
}

func (apiError *APIError) Error() string {
	// Nil-safe receiver keeps logging and cleanup helpers from panicking if a
	// zero error value is formatted accidentally.
	if apiError == nil {
		return "voice service error"
	}
	code := apiError.Code
	if code == "" {
		code = "VOICE_SERVICE_ERROR"
	}
	message := apiError.Message
	if message == "" {
		message = "Voice service request failed."
	}
	// Include transport status only when available; locally derived profile
	// errors leave HTTPStatus zero and should not print a fake status code.
	if apiError.HTTPStatus > 0 {
		return fmt.Sprintf(
			"voice service error %d (%s): %s",
			apiError.HTTPStatus,
			code,
			message,
		)
	}
	return fmt.Sprintf("voice service error (%s): %s", code, message)
}
