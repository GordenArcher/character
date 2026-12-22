package wav_test

import (
	"encoding/binary"
	"testing"

	"github.com/GordenArcher/character/desktop/bridge/wav"
)

func TestEncodeWritesPCM16MonoHeaderAndPayload(t *testing.T) {
	pcm := []byte{1, 0, 2, 0, 3, 0, 4, 0}
	encoded, err := wav.Encode(wav.Format{SampleRateHz: 32000, Channels: 1}, pcm)
	if err != nil {
		t.Fatal(err)
	}

	if len(encoded) != 44+len(pcm) {
		t.Fatalf("unexpected WAV length %d", len(encoded))
	}
	if string(encoded[0:4]) != "RIFF" || string(encoded[8:12]) != "WAVE" ||
		string(encoded[12:16]) != "fmt " || string(encoded[36:40]) != "data" {
		t.Fatal("WAV chunk identifiers are missing")
	}
	if got := binary.LittleEndian.Uint32(encoded[4:8]); got != uint32(36+len(pcm)) {
		t.Fatalf("unexpected RIFF size %d", got)
	}
	if got := binary.LittleEndian.Uint32(encoded[16:20]); got != 16 {
		t.Fatalf("unexpected fmt chunk size %d", got)
	}
	if got := binary.LittleEndian.Uint16(encoded[20:22]); got != 1 {
		t.Fatalf("unexpected format tag %d", got)
	}
	if got := binary.LittleEndian.Uint16(encoded[22:24]); got != 1 {
		t.Fatalf("unexpected channel count %d", got)
	}
	if got := binary.LittleEndian.Uint32(encoded[24:28]); got != 32000 {
		t.Fatalf("unexpected sample rate %d", got)
	}
	if got := binary.LittleEndian.Uint32(encoded[28:32]); got != 64000 {
		t.Fatalf("unexpected byte rate %d", got)
	}
	if got := binary.LittleEndian.Uint16(encoded[32:34]); got != 2 {
		t.Fatalf("unexpected block align %d", got)
	}
	if got := binary.LittleEndian.Uint16(encoded[34:36]); got != 16 {
		t.Fatalf("unexpected bits per sample %d", got)
	}
	if got := binary.LittleEndian.Uint32(encoded[40:44]); got != uint32(len(pcm)) {
		t.Fatalf("unexpected data size %d", got)
	}
	if string(encoded[44:]) != string(pcm) {
		t.Fatal("PCM payload changed during WAV encoding")
	}
}

func TestEncodeRejectsInvalidInputs(t *testing.T) {
	cases := []struct {
		name   string
		format wav.Format
		pcm    []byte
	}{
		{name: "empty PCM", format: wav.Format{SampleRateHz: 32000, Channels: 1}},
		{name: "bad rate", format: wav.Format{SampleRateHz: 0, Channels: 1}, pcm: []byte{1, 0}},
		{name: "bad channels", format: wav.Format{SampleRateHz: 32000, Channels: 3}, pcm: []byte{1, 0, 2, 0, 3, 0}},
		{name: "misaligned PCM", format: wav.Format{SampleRateHz: 32000, Channels: 2}, pcm: []byte{1, 0, 2}},
	}
	for _, testCase := range cases {
		t.Run(testCase.name, func(t *testing.T) {
			if _, err := wav.Encode(testCase.format, testCase.pcm); err == nil {
				t.Fatal("expected WAV encoding to fail")
			}
		})
	}
}
