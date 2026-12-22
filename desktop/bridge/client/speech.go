package client

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"strings"

	"github.com/GordenArcher/character/desktop/bridge/contract"
	"github.com/GordenArcher/character/desktop/bridge/stream"
)

const (
	streamContentType    = "application/x-ndjson"
	uuidByteCount        = 16
	uuidVersionByteIndex = 6
	uuidVariantByteIndex = 8
	uuidVersionFourMask  = 0x40
	uuidVariantMask      = 0x80
)

// Synthesize sends one speech request and forwards validated stream events to
// callbacks. A blank request ID is generated locally so error events from this
// request can still be correlated before the service validates the payload.
func (client *Client) Synthesize(
	ctx context.Context,
	request contract.SpeechRequest,
	callbacks stream.Callbacks,
) (stream.Completed, error) {
	// Fill omitted schema and ID fields locally so callers only supply speaking
	// content; explicit wrong versions still reach service validation.
	if request.SchemaVersion == "" {
		request.SchemaVersion = contract.SchemaVersion
	}
	if request.RequestID == "" {
		request.RequestID = newRequestID()
	}

	payload, err := json.Marshal(request)
	if err != nil {
		return stream.Completed{}, err
	}
	httpRequest, err := http.NewRequestWithContext(
		ctx,
		http.MethodPost,
		client.baseURL+"/v1/speech",
		bytes.NewReader(payload),
	)
	if err != nil {
		return stream.Completed{}, err
	}
	// Accept announces NDJSON, while Content-Type describes the JSON request
	// body; the service may still answer validation failures with an envelope.
	httpRequest.Header.Set("Content-Type", "application/json")
	httpRequest.Header.Set("Accept", streamContentType)

	response, err := client.httpClient.Do(httpRequest)
	if err != nil {
		return stream.Completed{}, fmt.Errorf("voice service request failed: %w", err)
	}
	// Keep the response body closing scoped to Synthesize so callback errors
	// also release the underlying connection.
	defer response.Body.Close()

	if response.StatusCode < http.StatusOK ||
		response.StatusCode >= http.StatusMultipleChoices {
		// Error responses have two shapes in this service, so parse both before
		// returning; never hand an error body to the speech decoder.
		return stream.Completed{}, decodeSpeechFailure(
			response,
			request.RequestID,
		)
	}
	// A 2xx JSON envelope on /v1/speech is contract drift, not a speech stream.
	if !isStreamContentType(response.Header.Get("Content-Type")) {
		return stream.Completed{}, invalidResponse(response.StatusCode)
	}

	completed, err := stream.Decode(
		response.Body,
		request.RequestID,
		request.VoiceProfileID,
		callbacks,
	)
	// Decoder already validated event order and PCM lengths before callbacks
	// ran; preserve its protocol or callback error for the caller.
	if err != nil {
		return stream.Completed{}, err
	}
	return completed, nil
}

func isStreamContentType(contentType string) bool {
	// Ignore case and charset parameters added by proxies or future servers.
	return strings.HasPrefix(
		strings.ToLower(strings.TrimSpace(contentType)),
		streamContentType,
	)
}

// The Go service emits the response envelope for validation failures and an
// NDJSON error event for profile/language rejections, so accept both shapes.
func decodeSpeechFailure(
	response *http.Response,
	requestID string,
) error {
	body, err := readLimited(response.Body, maxEnvelopeBytes)
	if err != nil {
		return fmt.Errorf("voice service error response failed: %w", err)
	}

	if isStreamContentType(response.Header.Get("Content-Type")) {
		// NDJSON errors still carry status and retryability even though the body
		// is not an envelope.
		line := firstNonEmptyLine(body)
		return decodeSpeechErrorLine(line, requestID, response.StatusCode)
	}

	// Envelope errors include field-level validation errors; preserve them, but
	// replace malformed bodies with INVALID_RESPONSE for a stable error code.
	_, envelopeErr := decodeEnvelope(body, response.StatusCode)
	if envelopeErr != nil {
		var apiError *contract.APIError
		if errors.As(envelopeErr, &apiError) &&
			apiError.Code != "INVALID_RESPONSE" {
			return apiError
		}
	}
	return invalidResponse(response.StatusCode)
}

func firstNonEmptyLine(body []byte) []byte {
	// Skip blank keep-alive lines before reading the first NDJSON event.
	for _, line := range bytes.Split(body, []byte("\n")) {
		trimmed := bytes.TrimSpace(line)
		if len(trimmed) > 0 {
			return trimmed
		}
	}
	return nil
}

// Decode a single pre-stream error event and keep its request ID check strict
// so an unrelated response cannot mask a failed speech request.
func decodeSpeechErrorLine(
	line []byte,
	requestID string,
	statusCode int,
) error {
	// An empty error body still needs a typed error for the caller's UI.
	if len(line) == 0 {
		return invalidResponse(statusCode)
	}
	var event struct {
		Type      string  `json:"type"`
		RequestID *string `json:"request_id"`
		Code      *string `json:"code"`
		Message   *string `json:"message"`
		Retryable *bool   `json:"retryable"`
	}
	// Pointers detect missing required fields; the request ID must match this
	// call or a stale response could be shown as the current failure.
	if err := json.Unmarshal(line, &event); err != nil ||
		event.Type != "error" ||
		event.RequestID == nil ||
		*event.RequestID != requestID ||
		event.Code == nil ||
		event.Message == nil ||
		event.Retryable == nil {
		return invalidResponse(statusCode)
	}
	return &contract.APIError{
		HTTPStatus: statusCode,
		Code:       *event.Code,
		Message:    *event.Message,
		RequestID:  *event.RequestID,
		Retryable:  *event.Retryable,
	}
}

func newRequestID() string {
	var value [uuidByteCount]byte
	if _, err := rand.Read(value[:]); err != nil {
		// A random failure here is practically impossible, but a deterministic
		// non-nil fallback keeps the request shape valid for the service error.
		return "00000000-0000-4000-8000-000000000000"
	}
	// Set RFC 4122 version/variant bits so service UUID validators accept IDs
	// generated by the desktop without adding a uuid dependency.
	value[uuidVersionByteIndex] = (value[uuidVersionByteIndex] & 0x0f) | uuidVersionFourMask
	value[uuidVariantByteIndex] = (value[uuidVariantByteIndex] & 0x3f) | uuidVariantMask
	encoded := hex.EncodeToString(value[:])
	return encoded[:8] + "-" + encoded[8:12] + "-" + encoded[12:16] +
		"-" + encoded[16:20] + "-" + encoded[20:]
}
