# ClipCheck

ClipCheck is a small command-line tool that checks a video for common export
problems before you upload it to Instagram Reels, YouTube Shorts, TikTok, or
YouTube.

It can warn you about problems such as:

- a landscape export when the platform expects vertical video;
- an aspect ratio that is not close to 9:16;
- low resolution or an unusual frame rate;
- a video or audio codec that may not upload cleanly;
- missing audio;
- rotation metadata that can make a video appear sideways;
- very large files;
- optional deep audio checks for loudness and long silent sections.

ClipCheck only reads your video. It never modifies the input file.

## Requirements

- Python 3.10 or newer
- FFmpeg, which provides `ffprobe` and `ffmpeg`

Check that FFmpeg is installed:

```bash
ffprobe -version
ffmpeg -version
```

## Install from source

```bash
git clone https://github.com/Aryan0704/clipcheck.git
cd clipcheck
python -m pip install .
```

## Usage

Check a vertical video for Reels:

```bash
clipcheck my-video.mp4 --platform reels
```

Check a video for YouTube Shorts and include the deeper audio analysis:

```bash
clipcheck my-video.mp4 --platform shorts --deep
```

Get machine-readable output for scripts or CI:

```bash
clipcheck my-video.mp4 --platform tiktok --json
```

Make warnings fail the command as well as errors:

```bash
clipcheck my-video.mp4 --platform reels --strict
```

Supported platform presets:

- `generic`
- `reels`
- `shorts`
- `tiktok`
- `youtube`

## Example output

```text
ClipCheck: my-video.mp4
Platform: reels

[i] Resolution: 1080×1920 (0.562:1 display aspect ratio).
[✓] Orientation: Vertical video, as expected for short-form platforms.
[✓] Aspect ratio: Close to the recommended 9:16 aspect ratio.
[✓] Sharpness: At least 1080×1920, a good short-form export size.
[✓] Frame rate: 30.00 fps.
[✓] Video codec: H264.
[i] Duration: 42.0 seconds.
[✓] Audio: AAC, 48000 Hz, 2 channel(s).
[i] File size: 18.4 MB.

Summary: 6 passed, 0 warning(s), 0 failure(s), 3 info item(s).
```

## Exit codes

- `0`: no failures were found. Warnings may still be present unless `--strict`
  is used.
- `1`: at least one failure was found, or warnings were found with `--strict`.
- `2`: the file could not be inspected, for example because `ffprobe` is
  missing or the input is not a readable video.

## Development

Run the tests with Python's built-in test runner:

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md).

## Roadmap ideas

- Optional export presets that create a corrected copy with FFmpeg.
- Caption safe-area overlays for short-form platforms.
- Batch checking for a folder of videos.
- More platform presets as upload requirements change.

## License

MIT. See [LICENSE](LICENSE).
