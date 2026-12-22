import unittest

from ml.voice.data.transcript import (
    clean_transcript_text,
    group_transcript_segments,
)


class PrepareDatasetTests(unittest.TestCase):
    def test_clean_transcript_text_keeps_punctuation_attached(self):
        # The frontend treats punctuation as prosody, so keep it on its word.
        self.assertEqual(
            clean_transcript_text("  It is cedis , not cities . "),
            "It is cedis, not cities.",
        )

    def test_group_transcript_segments_merges_short_fragments(self):
        segments = [
            {"start": 0.0, "end": 0.8, "text": "Good morning"},
            {"start": 0.85, "end": 1.5, "text": "everyone."},
            {"start": 2.2, "end": 3.0, "text": "How are you?"},
        ]
        groups = group_transcript_segments(segments)

        # Adjacent fragments from one continuous utterance belong together.
        self.assertEqual(len(groups), 1)
        self.assertEqual(
            [segment["text"] for segment in groups[0]],
            ["Good morning", "everyone.", "How are you?"],
        )

    def test_group_transcript_segments_splits_long_pause(self):
        segments = [
            {"start": 0.0, "end": 3.0, "text": "First sentence."},
            {"start": 5.5, "end": 7.5, "text": "Second sentence."},
        ]
        groups = group_transcript_segments(segments)

        # The pause is a real utterance boundary, not blank training material.
        self.assertEqual(len(groups), 2)
