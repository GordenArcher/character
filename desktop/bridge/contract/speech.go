package contract

// SpeechRequest mirrors the version 1 request schema. Optional fields use
// omitempty so absent values fall back to the service contract defaults rather
// than overriding them with Go zero values.
type SpeechRequest struct {
	SchemaVersion  string `json:"schema_version"`
	RequestID      string `json:"request_id"`
	VoiceProfileID string `json:"voice_profile_id"`
	Text           string `json:"text"`
	Language       string `json:"language,omitempty"`
	Stream         bool   `json:"stream,omitempty"`
}
