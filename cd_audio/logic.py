"""Read embedded cue sheets and describe lossless track boundaries."""
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Track:
    number: int
    title: str
    start: int
    end: int
    name: str


def _metaflac(path, *options):
    result = subprocess.run(
        ["metaflac", "--no-utf8-convert", *options, str(path)], stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=False,
    )
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", "replace").strip()
                         or "metaflac failed")
    return result.stdout.decode("utf-8-sig", "replace")


def _filename(text):
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", text).strip(" .")
    return text or "Track"


def parse_cue(cue, rate, total):
    if rate <= 0 or total <= 0 or rate % 75:
        raise ValueError("Unsupported sample rate or empty FLAC")
    tracks = []
    current = None
    files = 0
    for line in cue.splitlines():
        line = line.strip()
        match = re.match(r'^(\S+)(?:\s+(.*))?$', line)
        if not match:
            continue
        command, value = match.group(1).upper(), (match.group(2) or "").strip()
        if command == "FILE":
            files += 1
        elif command == "TRACK":
            match = re.fullmatch(r'(\d+)\s+(\S+)', value, re.I)
            if not match or match.group(2).upper() != "AUDIO":
                raise ValueError("Only audio tracks in a single-file cue are supported")
            current = {"number": int(match.group(1)), "title": "", "start": None}
            tracks.append(current)
        elif command == "TITLE" and current is not None:
            current["title"] = value[1:-1] if value.startswith('"') and value.endswith('"') else value
        elif command == "INDEX" and current is not None:
            match = re.fullmatch(r'(\d+)\s+(\d+):(\d+):(\d+)', value)
            if not match:
                raise ValueError("Invalid cue INDEX")
            index, minutes, seconds, frames = map(int, match.groups())
            if seconds >= 60 or frames >= 75:
                raise ValueError("Invalid cue time")
            if index == 1:
                if current["start"] is not None:
                    raise ValueError("Duplicate INDEX 01")
                current["start"] = (minutes * 60 * 75 + seconds * 75 + frames) * (rate // 75)
    if files != 1 or not tracks:
        raise ValueError("Cue sheet must describe one file and at least one audio track")
    if any(t["start"] is None for t in tracks):
        raise ValueError("Every track needs INDEX 01")
    starts = [t["start"] for t in tracks]
    numbers = [t["number"] for t in tracks]
    if (starts != sorted(set(starts)) or starts[-1] >= total
            or numbers != sorted(set(numbers)) or numbers[0] < 1):
        raise ValueError("Invalid track order or boundaries")
    result = []
    for i, track in enumerate(tracks):
        title = track["title"] or f"Track {track['number']:02d}"
        name = f"{track['number']:02d} - {_filename(title)}.wav"
        result.append(Track(track["number"], title, track["start"],
                            starts[i + 1] if i + 1 < len(starts) else total, name))
    return result


def read_album(path):
    path = Path(path)
    if path.suffix.lower() != ".flac" or not path.is_file():
        raise ValueError("Select a local FLAC file")
    info = _metaflac(path, "--show-sample-rate", "--show-total-samples").splitlines()
    if len(info) != 2:
        raise ValueError("Cannot read FLAC stream information")
    rate, total = map(int, info)
    tag = _metaflac(path, "--show-tag=CUESHEET")
    cue = tag[len("CUESHEET="):] if tag.upper().startswith("CUESHEET=") else ""
    if not cue.strip() and _metaflac(path, "--list", "--block-type=CUESHEET").strip():
        with tempfile.TemporaryDirectory() as directory:
            exported = Path(directory) / "album.cue"
            _metaflac(path, f"--export-cuesheet-to={exported}")
            cue = exported.read_text(encoding="utf-8-sig", errors="replace")
    if not cue.strip():
        raise ValueError("No embedded CUESHEET block or CUESHEET tag")
    return rate, parse_cue(cue, rate, total)
