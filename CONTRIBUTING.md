# Contributing to ClipCheck

Thanks for helping improve ClipCheck.

## Before you start

- Search existing issues before opening a new one.
- For a bug report, include your operating system, Python version, FFmpeg
  version, the command you ran, and the full ClipCheck output.
- Do not upload private or copyrighted videos to an issue. A small generated
  test video or the `ffprobe` JSON output is usually enough.

## Development setup

```bash
git clone https://github.com/Aryan0704/clipcheck.git
cd clipcheck
PYTHONPATH=src python -m unittest discover -s tests -v
```

ClipCheck uses only Python's standard library. Please avoid adding a runtime
dependency unless it solves a problem that the standard library and FFmpeg
cannot reasonably solve.

## Pull requests

- Keep changes small and focused.
- Add or update tests for behaviour changes.
- Update the README when user-facing behaviour changes.
- Explain why the change is useful for people exporting videos.

## Maintainer notes

Platform upload rules change over time. When adding or changing a platform
preset, link to the platform documentation or another reliable source in the
pull request description.
