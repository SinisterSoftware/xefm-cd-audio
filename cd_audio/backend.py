"""Read-only virtual WAV tracks backed by one local FLAC file."""
import errno
import io
import os
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import quote, unquote

from xefm.path_base import ReadOnlyPathImpl, UriStatResult

from .logic import read_album


def album_uri(path):
    return "cdaudio://" + quote(Path(path).resolve().as_posix(), safe="/:") + "#"


def split_uri(uri):
    if not uri.startswith("cdaudio://"):
        raise ValueError("Not a CD Audio URI")
    album, sep, key = uri[len("cdaudio://"):].partition("#")
    if not sep or not album:
        raise ValueError("Invalid CD Audio URI")
    return Path(unquote(album)), key


class AlbumPath(ReadOnlyPathImpl):
    SCHEME = "cdaudio"
    READ_ONLY_MESSAGE = "CD Audio tracks are read-only"
    _cache = {}

    def parse_uri(self, uri):
        self._album, key = split_uri(uri)
        return key

    def root_prefix(self):
        return album_uri(self._album)

    @property
    def parent(self):
        if self.key:
            return self.at("")
        return type(self.at(""))(self._album.parent)

    def _tracks(self):
        info = self._album.stat()
        signature = (info.st_mtime_ns, info.st_size)
        cached = self._cache.get(str(self._album))
        if cached is None or cached[0] != signature:
            rate, tracks = read_album(self._album)
            cached = (signature, rate, {track.name: track for track in tracks})
            self._cache[str(self._album)] = cached
        return cached[2]

    def exists(self):
        if not self._album.is_file():
            return False
        return not self.key or self.key in self._tracks()

    def is_dir(self):
        return not self.key and self.exists()

    def iterdir(self):
        if not self.is_dir():
            raise NotADirectoryError(str(self))
        for name in self._tracks():
            yield self.child(name)

    def stat(self):
        modified = self._album.stat().st_mtime
        if self.is_dir():
            return UriStatResult(mtime=modified, is_dir=True)
        if self.key not in self._tracks():
            raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), str(self))
        # FLAC decides the WAV header and sample width; the exact size is unknown.
        return UriStatResult(mtime=modified)

    def open(self, mode="r", buffering=-1, encoding=None, errors=None, newline=None):
        if mode not in ("r", "rt", "rb"):
            raise OSError(errno.EROFS, self.READ_ONLY_MESSAGE, str(self))
        if self.is_dir():
            raise IsADirectoryError(str(self))
        track = self._tracks().get(self.key)
        if track is None:
            raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), str(self))
        output = tempfile.TemporaryFile(mode="w+b")
        try:
            result = subprocess.run(
                ["flac", "--silent", "--decode", "--stdout",
                 f"--skip={track.start}", f"--until={track.end}", str(self._album)],
                stdout=output, stderr=subprocess.PIPE, check=False,
            )
            if result.returncode:
                raise OSError(result.stderr.decode("utf-8", "replace").strip()
                              or "FLAC track decoding failed")
            output.seek(0)
            if mode == "rb":
                return output
            return io.TextIOWrapper(output, encoding=encoding, errors=errors, newline=newline)
        except BaseException:
            output.close()
            raise


SCHEME = {"class": AlbumPath, "override": True}
