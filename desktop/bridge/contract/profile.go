package contract

const ProfileStatusReady = "ready"

// Health is decoded from the service's health envelope; the client rejects a
// successful response when Ready is false because the endpoint should not lie.
type Health struct {
	Ready bool `json:"ready"`
}

type VoiceProfile struct {
	ID           string `json:"id"`
	DisplayName  string `json:"display_name"`
	Language     string `json:"language"`
	ModelVersion string `json:"model_version"`
	Status       string `json:"status"`
}

type VoiceProfilesData struct {
	Profiles []VoiceProfile `json:"profiles"`
}
