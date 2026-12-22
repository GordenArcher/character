package client

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"strings"
	"time"

	"github.com/GordenArcher/character/desktop/bridge/contract"
)

const (
	defaultBaseURL             = "http://127.0.0.1:9881"
	maxEnvelopeBytes           = 1024 * 1024
	dialTimeout                = 5 * time.Second
	tlsHandshakeTimeout        = 5 * time.Second
	responseHeaderTimeout      = 120 * time.Second
	idleConnectionTimeout      = 90 * time.Second
	maximumIdleConnections     = 4
	maximumIdleConnectionsHost = 2
)

type Config struct {
	BaseURL    string
	HTTPClient *http.Client
}

type Client struct {
	baseURL    string
	httpClient *http.Client
}

// New validates the loopback service address and supplies a client with
// bounded connection setup. Whole-request timeouts stay on caller contexts so
// long, quality-first synthesis is not cut off by an opaque HTTP default.
func New(config Config) (*Client, error) {
	baseURL := strings.TrimSpace(config.BaseURL)
	// Empty config uses the loopback default so CLI and desktop settings agree.
	if baseURL == "" {
		baseURL = defaultBaseURL
	}
	parsed, err := url.Parse(baseURL)
	// Relative URLs would make endpoint concatenation ambiguous, so require an
	// absolute HTTP(S) origin before any request is created.
	if err != nil ||
		(parsed.Scheme != "http" && parsed.Scheme != "https") ||
		parsed.Host == "" {
		return nil, errors.New("voice service URL must be an absolute http or https URL")
	}

	httpClient := config.HTTPClient
	// Tests and the desktop shell can inject a client; otherwise keep local
	// transport settings owned by this package.
	if httpClient == nil {
		transport := &http.Transport{
			// Local voice traffic must not inherit a desktop proxy setting and
			// accidentally leave the machine.
			Proxy: nil,
			DialContext: (&net.Dialer{
				Timeout:   dialTimeout,
				KeepAlive: 30 * time.Second,
			}).DialContext,
			TLSHandshakeTimeout:   tlsHandshakeTimeout,
			ResponseHeaderTimeout: responseHeaderTimeout,
			IdleConnTimeout:       idleConnectionTimeout,
			MaxIdleConns:          maximumIdleConnections,
			MaxIdleConnsPerHost:   maximumIdleConnectionsHost,
		}
		// Do not set http.Client.Timeout here; it would count model generation
		// time against the entire stream and make long phrases fail randomly.
		httpClient = &http.Client{Transport: transport}
	}

	return &Client{
		baseURL:    strings.TrimRight(baseURL, "/"),
		httpClient: httpClient,
	}, nil
}

// Health treats a successful envelope with ready=false as malformed because
// the service should report unavailability through its error envelope.
func (client *Client) Health(ctx context.Context) (contract.Health, error) {
	envelope, err := client.getEnvelope(ctx, "/health")
	if err != nil {
		return contract.Health{}, err
	}
	var health contract.Health
	// Missing or mismatched readiness fields mean the /health contract drifted.
	if err := json.Unmarshal(envelope.Data, &health); err != nil || !health.Ready {
		return contract.Health{}, invalidResponse(http.StatusOK)
	}
	return health, nil
}

// VoiceProfiles returns raw profile metadata so the desktop UI can show
// training or unavailable entries without asking speech generation to guess.
func (client *Client) VoiceProfiles(
	ctx context.Context,
) ([]contract.VoiceProfile, error) {
	envelope, err := client.getEnvelope(ctx, "/v1/voices")
	if err != nil {
		return nil, err
	}
	var data contract.VoiceProfilesData
	// Keep decode errors behind INVALID_RESPONSE so malformed data never looks
	// like an empty profile list in the UI.
	if err := json.Unmarshal(envelope.Data, &data); err != nil {
		return nil, invalidResponse(http.StatusOK)
	}
	return data.Profiles, nil
}

// SelectVoice resolves an explicit profile ID and refuses unavailable entries.
// There is deliberately no default or fallback profile in the bridge; the UI
// must surface the missing profile instead of speaking in another voice.
func (client *Client) SelectVoice(
	ctx context.Context,
	profileID string,
) (contract.VoiceProfile, error) {
	// Reject an empty selection before network I/O so it cannot turn into a
	// default voice somewhere downstream.
	if strings.TrimSpace(profileID) == "" {
		return contract.VoiceProfile{}, &contract.APIError{
			Code:    "PROFILE_UNAVAILABLE",
			Message: "A voice profile ID is required.",
		}
	}

	profiles, err := client.VoiceProfiles(ctx)
	if err != nil {
		return contract.VoiceProfile{}, err
	}
	for _, profile := range profiles {
		// Match the exact allowlisted ID; no fuzzy fallback to another voice.
		if profile.ID != profileID {
			continue
		}
		// A listed but non-ready profile is still unavailable for playback.
		if profile.Status != contract.ProfileStatusReady {
			return contract.VoiceProfile{}, &contract.APIError{
				Code:    "PROFILE_UNAVAILABLE",
				Message: "The requested voice profile is not ready.",
			}
		}
		return profile, nil
	}

	// Reaching this point means no profile matched the requested ID.
	return contract.VoiceProfile{}, &contract.APIError{
		Code:    "PROFILE_UNAVAILABLE",
		Message: "The requested voice profile is unavailable.",
	}
}

// getEnvelope centralizes status/body validation so health and profile reads
// fail with the same typed API error a speech request would produce.
func (client *Client) getEnvelope(
	ctx context.Context,
	path string,
) (contract.Envelope, error) {
	request, err := http.NewRequestWithContext(
		ctx,
		http.MethodGet,
		client.baseURL+path,
		nil,
	)
	if err != nil {
		return contract.Envelope{}, err
	}

	response, err := client.httpClient.Do(request)
	if err != nil {
		return contract.Envelope{}, fmt.Errorf("voice service request failed: %w", err)
	}
	// Close on every path so keep-alive connections are reusable for the next
	// utterance and a failed request cannot leak a socket.
	defer response.Body.Close()

	body, err := readLimited(response.Body, maxEnvelopeBytes)
	// Bound metadata reads before JSON parsing so a corrupt local server cannot
	// force the desktop to buffer unbounded data.
	if err != nil {
		return contract.Envelope{}, fmt.Errorf("voice service response failed: %w", err)
	}
	return decodeEnvelope(body, response.StatusCode)
}

// decodeEnvelope enforces the shared success/error split before method code
// reads Data, preventing an error payload from being decoded as profile data.
func decodeEnvelope(
	body []byte,
	statusCode int,
) (contract.Envelope, error) {
	var envelope contract.Envelope
	if err := json.Unmarshal(body, &envelope); err != nil {
		return contract.Envelope{}, invalidResponse(statusCode)
	}
	// The envelope must agree with the transport status; otherwise its success
	// or error classification cannot be trusted.
	if envelope.HTTPStatus != statusCode {
		return contract.Envelope{}, invalidResponse(statusCode)
	}

	if statusCode >= http.StatusBadRequest {
		// Error envelopes carry field errors only; success data is never read.
		if envelope.Status != "error" {
			return contract.Envelope{}, invalidResponse(statusCode)
		}
		code := envelope.Code
		// Preserve a missing-code fallback only for reporting; do not turn a
		// malformed server error into a success response.
		if code == "" {
			code = "VOICE_SERVICE_ERROR"
		}
		return contract.Envelope{}, &contract.APIError{
			HTTPStatus: statusCode,
			Code:       code,
			Message:    envelope.Message,
			RequestID:  envelope.RequestID,
			Errors:     envelope.Errors,
		}
	}

	// A 2xx envelope without a real success payload is contract drift, not an
	// empty result; reject it before callers try to unmarshal Data.
	if envelope.Status != "success" ||
		len(envelope.Data) == 0 ||
		string(envelope.Data) == "null" {
		return contract.Envelope{}, invalidResponse(statusCode)
	}
	return envelope, nil
}

// Control responses are small metadata envelopes; cap reads so a compromised
// local endpoint cannot exhaust desktop memory before JSON validation.
func readLimited(reader io.Reader, limit int64) ([]byte, error) {
	// Read one extra byte so exceeding the limit is detectable after ReadAll.
	data, err := io.ReadAll(io.LimitReader(reader, limit+1))
	if err != nil {
		return nil, err
	}
	if int64(len(data)) > limit {
		return nil, errors.New("response exceeded the maximum allowed size")
	}
	return data, nil
}

func invalidResponse(statusCode int) error {
	return &contract.APIError{
		HTTPStatus: statusCode,
		Code:       "INVALID_RESPONSE",
		Message:    "Voice service returned an unexpected response.",
	}
}
