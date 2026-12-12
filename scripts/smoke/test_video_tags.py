#!/usr/bin/env python3
"""Checks that core's Save Video keeps no phone or camera tags (patches/comfyui/no-camera-tags-in-saved-videos.patch).

A short clip tagged as a phone tags it (location, make, model, the time of filming, Apple's location key) goes
through VideoFromFile.save_to twice: as it is (the streams copied) and trimmed (encoded again). Each result must
carry no such tag, in the container or in a stream, and must keep the prompt tag Save Video writes. Prints PASS or
FAIL per check; exits 1 on a failure.

    scripts/tools/locked_run.sh --ro "$PWD/venv:/workspace/venv" --ro "$PWD/ComfyUI:/workspace/ComfyUI" \\
        --ro "$PWD/scripts/smoke:/t" videotags -- /workspace/venv/bin/python -I /t/test_video_tags.py
"""
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, "/workspace/ComfyUI")
from comfy_api.latest import InputImpl  # noqa: E402

LEAKS = ("location", "make", "model", "creation_time", "com.apple", "com.android", "gps")
failed = False


def check(name, ok, detail=""):
    global failed
    failed |= not ok
    print(f"{'PASS' if ok else 'FAIL'} {name}" + ("" if ok else f": {detail}"))


def tags(path):
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags:stream_tags",
                                       "-of", "json", path], check=True, capture_output=True, text=True).stdout)
    found = dict(probe.get("format", {}).get("tags", {}))
    for stream in probe.get("streams", []):
        found.update({f"stream {k}": v for k, v in stream.get("tags", {}).items()})
    return found


def leaks(found):
    return sorted(k for k in found if any(word in k.lower() for word in LEAKS))


folder = tempfile.mkdtemp()
phone = os.path.join(folder, "phone.mp4")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=2",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-movflags", "use_metadata_tags",
                "-metadata", "location=+60.1699+024.9384/", "-metadata", "make=Apple",
                "-metadata", "model=iPhone 15", "-metadata", "creation_time=2026-12-01T10:00:00Z",
                "-metadata", "com.apple.quicktime.location.ISO6709=+60.1699+024.9384+010.000/",
                "-metadata:s:v", "creation_time=2026-12-01T10:00:00Z", phone], check=True)
check("the tagged clip carries the phone's tags", len(leaks(tags(phone))) >= 4, tags(phone))

video = InputImpl.VideoFromFile(phone)
for name, source in (("copied", video), ("encoded again", video.as_trimmed(start_time=0.5, duration=1.0))):
    out = os.path.join(folder, f"{name.replace(' ', '_')}.mp4")
    source.save_to(out, metadata={"prompt": {"1": {"class_type": "SaveVideo"}}})
    found = tags(out)
    check(f"{name}: no location, device or filming time", not leaks(found), leaks(found))
    check(f"{name}: Save Video's prompt tag kept", "prompt" in found, sorted(found))
sys.exit(1 if failed else 0)
