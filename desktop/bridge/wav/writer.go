package wav

import (
	"encoding/binary"
	"errors"
	"math"
)

const (
	bitsPerSample       = 16
	bytesPerSample      = bitsPerSample / 8
	formatTagPCM        = 1
	riffChunkSizeOffset = 4
	waveFormatOffset    = 8
	formatChunkOffset   = 12
	formatChunkSize     = 16
	formatTagOffset     = 20
	channelsOffset      = 22
	sampleRateOffset    = 24
	byteRateOffset      = 28
	blockAlignOffset    = 32
	bitsPerSampleOffset = 34
	dataChunkOffset     = 36
	dataSizeOffset      = 40
	pcmDataOffset       = 44
	waveHeaderBytes     = pcmDataOffset
	maximumChannels     = 2
	maximumUint32Value  = math.MaxUint32
)

type Format struct {
	SampleRateHz int
	Channels     int
}

// Encode writes a PCM S16LE WAV around already validated stream chunks. The
// desktop can use the same bytes for a file cache or hand them to a player.
func Encode(format Format, pcm []byte) ([]byte, error) {
	// WAV header fields store rates and sizes in uint32; reject values that
	// would wrap before size arithmetic starts.
	if format.SampleRateHz <= 0 || format.SampleRateHz > maximumUint32Value {
		return nil, errors.New("WAV sample rate is out of range")
	}
	// The speech contract supports mono and stereo only.
	if format.Channels < 1 || format.Channels > maximumChannels {
		return nil, errors.New("WAV channel count is unsupported")
	}
	// Reject empty payloads before writing a header that claims valid audio.
	if len(pcm) == 0 {
		return nil, errors.New("WAV PCM data is empty")
	}

	blockAlign := format.Channels * bytesPerSample
	// Alignment is checked before size arithmetic so odd PCM lengths cannot
	// produce a header the player interprets as shifted samples.
	if len(pcm)%blockAlign != 0 {
		return nil, errors.New("WAV PCM data is not aligned to samples")
	}
	byteRate := uint64(format.SampleRateHz) * uint64(blockAlign)
	dataSize := uint64(len(pcm))
	// RIFF size excludes the first 8 bytes of its own header; both fields must
	// stay within uint32 for little-endian packing below.
	riffSize := uint64(waveHeaderBytes-8) + dataSize
	if byteRate > maximumUint32Value || riffSize > maximumUint32Value {
		return nil, errors.New("WAV size exceeds the format limit")
	}

	// Allocate once and fill the canonical 44-byte header directly to avoid an
	// external audio encoder dependency for a 16-bit PCM container.
	output := make([]byte, waveHeaderBytes+len(pcm))
	copy(output[0:4], "RIFF")
	binary.LittleEndian.PutUint32(output[riffChunkSizeOffset:], uint32(riffSize))
	copy(output[waveFormatOffset:waveFormatOffset+4], "WAVE")
	copy(output[formatChunkOffset:formatChunkOffset+4], "fmt ")
	binary.LittleEndian.PutUint32(output[formatChunkOffset+4:], formatChunkSize)
	binary.LittleEndian.PutUint16(output[formatTagOffset:], formatTagPCM)
	binary.LittleEndian.PutUint16(output[channelsOffset:], uint16(format.Channels))
	binary.LittleEndian.PutUint32(output[sampleRateOffset:], uint32(format.SampleRateHz))
	binary.LittleEndian.PutUint32(output[byteRateOffset:], uint32(byteRate))
	binary.LittleEndian.PutUint16(output[blockAlignOffset:], uint16(blockAlign))
	binary.LittleEndian.PutUint16(output[bitsPerSampleOffset:], bitsPerSample)
	copy(output[dataChunkOffset:dataChunkOffset+4], "data")
	binary.LittleEndian.PutUint32(output[dataSizeOffset:], uint32(dataSize))
	// Decoder already validated S16LE chunk layout, so payload bytes copy over
	// unchanged without resampling or byte swapping.
	copy(output[pcmDataOffset:], pcm)
	return output, nil
}
