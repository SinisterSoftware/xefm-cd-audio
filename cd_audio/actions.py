"""Actions for browsing and playing CD audio."""
import subprocess
import tempfile
import threading
from pathlib import Path

from .backend import album_uri, split_uri
from .logic import read_album


_player = None
_stop_requested = None


def _selection(ctx):
    entry = ctx.pane.focused
    if entry is None or entry.name == "..":
        raise ValueError("Select a FLAC file or a CD Audio track")
    value = str(entry.path)
    if value.startswith("cdaudio://"):
        album, key = split_uri(value)
        return album, key
    if "://" in value:
        raise ValueError("Only local FLAC files are supported")
    return Path(value), ""


def open_album(ctx):
    """Browse the focused FLAC's embedded cue sheet as a virtual folder."""
    try:
        album, key = _selection(ctx)
        if key:
            raise ValueError("Select the album FLAC, not a track")
        read_album(album)
        ctx.pane.cd(album_uri(album))
    except (OSError, ValueError) as error:
        ctx.message(f"CD Audio: {error}")


def play(ctx):
    """Play the focused album or track in the background."""
    global _player, _stop_requested
    try:
        album, key = _selection(ctx)
        rate, tracks = read_album(album)
        args = ["mpv", "--no-config", "--no-video", "--no-terminal"]
        if key:
            track = next((track for track in tracks if track.name == key), None)
            if track is None:
                raise ValueError("Track no longer exists")
            args += [f"--start={track.start / rate:.9f}",
                     f"--end={track.end / rate:.9f}"]
        args += ["--", str(album)]
        if _player is not None and _player.poll() is None:
            _stop_requested.set()
            _player.terminate()
        errors = tempfile.TemporaryFile(mode="w+b")
        try:
            player = subprocess.Popen(args, stdin=subprocess.DEVNULL,
                                      stdout=subprocess.DEVNULL, stderr=errors)
        except OSError:
            errors.close()
            raise
        stopped = threading.Event()
        _player, _stop_requested = player, stopped

        def work(job):
            try:
                while True:
                    job.checkpoint()
                    try:
                        code = player.wait(timeout=0.25)
                        break
                    except subprocess.TimeoutExpired:
                        continue
                if code and not stopped.is_set():
                    errors.seek(0)
                    detail = errors.read().decode("utf-8", "replace").strip()
                    raise RuntimeError(detail or f"mpv exited with status {code}")
            finally:
                if player.poll() is None:
                    player.terminate()
                    player.wait()
                errors.close()

        def done(done_ctx, outcome):
            if outcome.status == "failed":
                done_ctx.message(f"CD Audio: playback failed: {outcome.error}")
            elif outcome.status == "cancelled":
                done_ctx.message("CD Audio: playback cancelled")

        ctx.run_task("CD Audio playback", work, on_done=done, read_only=True)
        ctx.message("CD Audio: player launched")
    except (OSError, ValueError) as error:
        ctx.message(f"CD Audio: {error}")


def stop(ctx):
    """Stop the player started by this extension."""
    global _player
    if _player is None or _player.poll() is not None:
        ctx.message("CD Audio: no active playback")
        return
    try:
        _stop_requested.set()
        _player.terminate()
        _player = None
        ctx.message("CD Audio: playback stopped")
    except OSError as error:
        ctx.message(f"CD Audio: {error}")
