import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from cd_audio import actions
from cd_audio.backend import AlbumPath, album_uri, split_uri
from cd_audio.logic import parse_cue, read_album


CUE = '''TITLE "Album"
FILE "album.flac" WAVE
  TRACK 01 AUDIO
    TITLE "First"
    INDEX 01 00:00:00
  TRACK 02 AUDIO
    TITLE "Second"
    INDEX 01 00:01:00
'''


class CueTests(unittest.TestCase):
    def test_boundaries_and_filename(self):
        tracks = parse_cue(CUE.replace("Second", "Second/part"), 44100, 88200)
        self.assertEqual([(t.start, t.end) for t in tracks], [(0, 44100), (44100, 88200)])
        self.assertEqual(tracks[1].name, "02 - Second_part.wav")

    def test_invalid_or_unsupported_cue_is_rejected(self):
        for cue in [CUE.replace("00:01:00", "00:00:00"),
                    CUE.replace("00:01:00", "00:01:75"),
                    CUE.replace("TRACK 02 AUDIO", "TRACK 02 MODE1/2352"),
                    CUE.replace("    INDEX 01 00:01:00", ""),
                    CUE + '\nFILE "other.wav" WAVE\n']:
            with self.subTest(cue=cue), self.assertRaises(ValueError):
                parse_cue(cue, 44100, 88200)

    def test_play_track_uses_boundaries_and_stop(self):
        track = parse_cue(CUE, 44100, 88200)[1]
        entry = SimpleNamespace(name=track.name,
                                path=album_uri(Path("album.flac")) + track.name)
        tasks = []
        ctx = SimpleNamespace(pane=SimpleNamespace(focused=entry), message=lambda message: None,
                              run_task=lambda *args, **kwargs: tasks.append(args[1]))
        process = SimpleNamespace(poll=lambda: None, wait=lambda **kwargs: 0, terminate=Mock())
        with patch.object(actions, "read_album", return_value=(44100, [track])), \
                patch.object(actions.subprocess, "Popen", return_value=process) as popen, \
                patch.object(actions, "_player", None):
            actions.play(ctx)
            self.assertIn("--start=1.000000000", popen.call_args.args[0])
            self.assertIn("--end=2.000000000", popen.call_args.args[0])
            actions.stop(ctx)
            process.terminate.assert_called_once()
            tasks[0](SimpleNamespace(checkpoint=lambda: None))


@unittest.skipUnless(shutil.which("flac") and shutil.which("metaflac"),
                     "flac and metaflac are required")
class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.album = root / "album #1.flac"
        wav = root / "album.wav"
        self.samples = (bytes(range(256)) * (44100 * 2 * 4 // 256 + 1))[:44100 * 2 * 4]
        with wave.open(str(wav), "wb") as stream:
            stream.setnchannels(2)
            stream.setsampwidth(2)
            stream.setframerate(44100)
            stream.writeframes(self.samples)
        subprocess.run(["flac", "--silent", "-o", str(self.album), str(wav)], check=True)
        self.cue = root / "album.cue"
        self.cue.write_text(CUE, encoding="utf-8")

    def metaflac(self, option):
        subprocess.run(["metaflac", "--no-utf8-convert", option, str(self.album)], check=True)

    def test_tag_browse_and_copy_decode_exact_samples(self):
        self.cue.write_text(CUE.replace("Second", "\u66f2\u540d"), encoding="utf-8")
        self.metaflac(f"--set-tag-from-file=CUESHEET={self.cue}")
        rate, tracks = read_album(self.album)
        self.assertEqual(rate, 44100)
        self.assertEqual(tracks[1].title, "\u66f2\u540d")
        self.assertEqual(split_uri(album_uri(self.album)), (self.album, ""))
        backend = AlbumPath(album_uri(self.album) + tracks[1].name)
        self.assertTrue(backend.exists())
        with backend.open("rb") as decoded, wave.open(decoded, "rb") as stream:
            self.assertEqual(stream.getnframes(), 44100)
            self.assertEqual(stream.readframes(44100), self.samples[44100 * 4:])
        with self.assertRaises(OSError):
            backend.open("wb")

    def test_native_cuesheet_block_and_missing_cue(self):
        with self.assertRaisesRegex(ValueError, "No embedded"):
            read_album(self.album)
        self.metaflac(f"--import-cuesheet-from={self.cue}")
        _, tracks = read_album(self.album)
        self.assertEqual([(t.start, t.end) for t in tracks], [(0, 44100), (44100, 88200)])


if __name__ == "__main__":
    unittest.main()
