import unittest
from pathlib import Path

from clipcheck.cli import evaluate_probe, parse_rate


def make_probe(width=1080, height=1920, duration="42.0", audio=True):
    streams = [
        {
            "codec_type": "video",
            "codec_name": "h264",
            "width": width,
            "height": height,
            "avg_frame_rate": "30/1",
            "r_frame_rate": "30/1",
            "duration": duration,
        }
    ]
    if audio:
        streams.append(
            {
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "48000",
                "channels": 2,
            }
        )
    return {"streams": streams, "format": {"duration": duration}}


class ParseRateTests(unittest.TestCase):
    def test_parse_fraction(self):
        self.assertAlmostEqual(parse_rate("30000/1001"), 29.97, places=2)

    def test_parse_invalid_rate(self):
        self.assertIsNone(parse_rate("0/0"))
        self.assertIsNone(parse_rate(None))


class EvaluateProbeTests(unittest.TestCase):
    def test_good_reels_export_has_no_failures(self):
        report = evaluate_probe(
            Path("video.mp4"),
            make_probe(),
            platform="reels",
            file_size=10 * 1024 * 1024,
        )
        self.assertEqual(report.summary["fail"], 0)
        self.assertEqual(report.summary["warn"], 0)

    def test_landscape_reels_export_fails_orientation(self):
        report = evaluate_probe(
            Path("video.mp4"),
            make_probe(width=1920, height=1080),
            platform="reels",
            file_size=10 * 1024 * 1024,
        )
        orientation = next(check for check in report.checks if check.name == "Orientation")
        self.assertEqual(orientation.status, "fail")

    def test_missing_audio_warns(self):
        report = evaluate_probe(
            Path("video.mp4"),
            make_probe(audio=False),
            platform="shorts",
            file_size=1024,
        )
        audio = next(check for check in report.checks if check.name == "Audio")
        self.assertEqual(audio.status, "warn")

    def test_long_shorts_export_warns(self):
        report = evaluate_probe(
            Path("video.mp4"),
            make_probe(duration="240"),
            platform="shorts",
            file_size=1024,
        )
        duration = next(check for check in report.checks if check.name == "Short-form duration")
        self.assertEqual(duration.status, "warn")


if __name__ == "__main__":
    unittest.main()
