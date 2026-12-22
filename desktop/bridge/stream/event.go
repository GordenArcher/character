package stream

const (
	eventSpeechStarted   = "speech.started"
	eventAudioChunk      = "audio.chunk"
	eventViseme          = "viseme"
	eventSpeechCompleted = "speech.completed"
	eventError           = "error"
)

// Started includes the format every later audio chunk must match. The decoder
// records these values instead of relying on the caller to inspect them.
type Started struct {
	RequestID      string
	VoiceProfileID string
	SampleRateHz   int
	Channels       int
	Encoding       string
}

type AudioChunk struct {
	RequestID         string
	Sequence          int
	StartSample       int
	SamplesPerChannel int
	PCM16LE           []byte
}

type VisemeCue struct {
	RequestID   string
	StartSample int
	EndSample   int
	Viseme      string
	Confidence  *float64
}

type Completed struct {
	RequestID    string
	TotalSamples int
}

// Callbacks run synchronously while the response is read. Returning an error
// stops decoding immediately so the desktop can cancel playback or barge in.
type Callbacks struct {
	OnStarted   func(Started) error
	OnAudio     func(AudioChunk) error
	OnViseme    func(VisemeCue) error
	OnCompleted func(Completed) error
}
