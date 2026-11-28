"""Attach the five approved-language tracks to Exhale uploads."""
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlparse

LANGUAGES = ("en", "es", "pt-BR", "fr", "de")


def files_for_upload(fields):
    values = dict(fields)
    if values.get("user") != "Exhale_to_Sleep":
        return []
    data = Path(os.environ.get("APP_DATA", "/data"))
    parts = urlparse(values.get("video", "")).path.strip("/").split("/")
    if len(parts) != 3 or parts[0] != "share":
        raise ValueError("Exhale subtitles need the source job's shared video URL")
    share = json.loads((data / "shares.json").read_text())[parts[1]]
    voice_folder = data / share["job"] / "voice"
    marker = voice_folder / "zz-preserved-exhale.json"
    if marker.exists():
        voice = voice_folder / json.loads(marker.read_text())["voice"]["name"]
    else:
        voice = next(voice_folder.glob("*.mp3"))
    digest = hashlib.sha256()
    with voice.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    root = data / "sources/exhale-subtitles"
    registry = json.loads((root / "voice-registry.json").read_text())
    mode = registry.get(digest.hexdigest())
    if mode is None:
        raise ValueError("Prepare five subtitle tracks for this new Exhale voice before upload")
    files = []
    for index, language in enumerate(LANGUAGES):
        path = root / "tracks" / mode / f"{language}.srt"
        if not path.is_file():
            raise ValueError(f"Missing Exhale subtitle file: {language}")
        fields.extend([(f"youtube_subtitle_language_{index}", language),
                       (f"youtube_subtitle_name_{index}", "")])
        files.append((f"youtube_subtitle_file_{index}", path))
    return files
