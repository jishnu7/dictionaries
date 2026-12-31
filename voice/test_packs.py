"""Offline tests. Run from the repository root with python3 -m unittest voice.test_packs."""

import gzip
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import build
from voice import build as voice


class VoicePackTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(build, "DIST", self.root / "dist"))
        self.enterContext(patch.object(voice, "HERE", self.root))
        self.enterContext(patch.object(voice, "CACHE", self.root / "cache"))
        self.scheme = {"id": "ml", "lang": "ml", "version": 3, "file": "ml.zip"}
        build.DIST.mkdir()
        (build.DIST / "ml.json").write_text(json.dumps(self.scheme))
        self.index = build.DIST / "index.json"
        self.data = b"example"
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.model = {
            "source": "https://example.org/resolve/v1/", "name": "Malayalam",
            "version": 1, "license": "CC-BY-4.0", "author": "Adalat AI", "model": "Koyal",
            "files": {"encoder.onnx": {"size": len(self.data), "sha256": self.sha}},
        }
        (self.root / "beta1.json").write_text("[]")
        self.models = self.root / "models.json"
        self.models.write_text(json.dumps({"ml": self.model}))

    def test_shared_index(self):
        build.build_index()
        existing = json.loads(self.index.read_text())
        self.assertEqual(existing, {"version": 3, "schemes": [self.scheme]})
        voice.CACHE.mkdir()
        (voice.CACHE / self.sha).write_bytes(self.data)
        build.build_index(voices=True, base_url="https://example.org/v9/")
        result = json.loads(self.index.read_text())
        entry, = result.pop("voices")
        self.assertEqual(result, existing)
        self.assertEqual(entry["version"], 1)
        self.assertEqual(entry["url"], "https://example.org/v9/voice-ml.zip")
        archive = build.DIST / entry["file"]
        self.assertEqual(entry["sha256"], voice.digest(archive))
        self.assertEqual(entry["size"], archive.stat().st_size)
        with zipfile.ZipFile(archive) as z:
            self.assertEqual(z.read("encoder.onnx"), self.data)
            self.assertIn(b"Adalat AI", z.read("NOTICE.txt"))

    def test_bad_download_is_not_published(self):
        def bad_transfer(args, check):
            Path(args[args.index("--output") + 1]).write_bytes(b"corrupt")

        build.build_index()
        old = self.index.read_bytes()
        with patch.object(voice.subprocess, "run", side_effect=bad_transfer):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                build.build_index(voices=True)
        self.assertEqual(old, self.index.read_bytes())
        self.assertFalse((voice.CACHE / self.sha).exists())
        self.assertFalse((build.DIST / "voice-ml.zip").exists())

    def test_beta_one_links_are_preserved_without_rebuilding(self):
        legacy = json.loads(Path(__file__).with_name("beta1.json").read_text())
        self.assertEqual([p["id"] for p in legacy], ["voice-en", "voice-hi"])
        (self.root / "beta1.json").write_text(json.dumps(legacy))
        self.models.write_text("{}")
        build.build_index(voices=True, base_url="https://example.org/v12")
        self.assertEqual(json.loads(self.index.read_text())["voices"], legacy)
        for pack in legacy:
            self.assertEqual(pack["url"], "https://github.com/jishnu7/dictionaries/releases/download/v11/" + pack["file"])
            self.assertFalse((build.DIST / pack["file"]).exists())

    def test_tiny_pack_preserves_beta_hindi(self):
        voice.CACHE.mkdir()
        (voice.CACHE / self.sha).write_bytes(self.data)
        compressed = gzip.compress(self.data)
        key = hashlib.sha256(compressed).hexdigest()
        (voice.CACHE / key).write_bytes(compressed)
        for name in ("tinyasr", "silero"):
            (self.root / f"{name}-LICENSE.txt").write_text(name)
        tiny = dict(self.model, model="TinyASR", license="Apache-2.0", files={
            name: {"gzip": name + ".gz", "sha256": key, "size": len(compressed)}
            for name in ("model.tzf", "vad.onnx")
        })
        self.models.write_text(json.dumps({"hi": self.model, "tiny-hi": tiny}))
        legacy, new = voice.build_voices(build.DIST, "")
        self.assertEqual((legacy["id"], new["id"]), ("voice-hi", "voice-tiny-hi"))
        self.assertEqual(new["lang"], "hi")
        with zipfile.ZipFile(build.DIST / new["file"]) as archive:
            for name in tiny["files"]:
                self.assertEqual(archive.read(name), self.data)
            self.assertIn(b"silero", archive.read("NOTICE.txt"))
