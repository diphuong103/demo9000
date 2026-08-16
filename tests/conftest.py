import subprocess

import pytest


@pytest.fixture
def video_with_audio(tmp_path):
    path = tmp_path / "with_audio.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=1",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
            "-c:v", "libx264", "-c:a", "aac",
            "-shortest", str(path),
        ],
        capture_output=True,
        check=True,
    )
    return str(path)


@pytest.fixture
def video_without_audio(tmp_path):
    path = tmp_path / "no_audio.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=1",
            "-c:v", "libx264", "-an",
            str(path),
        ],
        capture_output=True,
        check=True,
    )
    return str(path)


@pytest.fixture
def silent_wav(tmp_path):
    path = tmp_path / "silence.wav"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
            "-t", "1",
            str(path),
        ],
        capture_output=True,
        check=True,
    )
    return str(path)
