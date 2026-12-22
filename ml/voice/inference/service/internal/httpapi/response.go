package httpapi

import (
	"bytes"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"io"
	"net/http"
)

type envelope struct {
	Status     string              `json:"status"`
	HTTPStatus int                 `json:"http_status"`
	Message    string              `json:"message"`
	Data       any                 `json:"data,omitempty"`
	Errors     map[string][]string `json:"errors,omitempty"`
	Code       string              `json:"code"`
	RequestID  string              `json:"request_id"`
	Meta       map[string]any      `json:"meta"`
}

// Keep success and error envelopes mutually exclusive; the UI relies on absent
// data/errors fields instead of null placeholders.
func writeEnvelope(
	writer http.ResponseWriter,
	statusCode int,
	message string,
	code string,
	requestID string,
	data any,
	errors map[string][]string,
) {
	response := envelope{
		Status:     "success",
		HTTPStatus: statusCode,
		Message:    message,
		Code:       code,
		RequestID:  requestID,
		Meta:       map[string]any{},
	}
	if statusCode >= http.StatusBadRequest {
		// Error payloads never carry data, even if a caller accidentally passed it.
		response.Status = "error"
		response.Errors = errors
	} else {
		response.Data = data
	}

	writer.Header().Set("Content-Type", "application/json; charset=utf-8")
	writer.Header().Set("Cache-Control", "no-store")
	writer.WriteHeader(statusCode)
	_ = json.NewEncoder(writer).Encode(response)
}

func writeSpeechError(
	writer http.ResponseWriter,
	statusCode int,
	requestID string,
	code string,
	message string,
	retryable bool,
) {
	writer.Header().Set("Content-Type", streamContentType)
	writer.Header().Set("Cache-Control", "no-store")
	writer.WriteHeader(statusCode)
	writeStreamEvent(
		writer,
		map[string]any{
			"type":       "error",
			"request_id": requestID,
			"code":       code,
			"message":    message,
			"retryable":  retryable,
		},
	)
}

func writeStreamEvent(writer io.Writer, event map[string]any) {
	var buffer bytes.Buffer
	if err := json.NewEncoder(&buffer).Encode(event); err == nil {
		_, _ = writer.Write(buffer.Bytes())
	}
}

// UUID v4 avoids adding a dependency just for request tracing.
func newRequestID() string {
	var value [16]byte
	if _, err := rand.Read(value[:]); err != nil {
		return "00000000-0000-4000-8000-000000000000"
	}
	// These bits mark the UUID version and variant before formatting.
	value[6] = (value[6] & 0x0f) | 0x40
	value[8] = (value[8] & 0x3f) | 0x80
	encoded := hex.EncodeToString(value[:])
	return encoded[:8] + "-" + encoded[8:12] + "-" + encoded[12:16] +
		"-" + encoded[16:20] + "-" + encoded[20:]
}
