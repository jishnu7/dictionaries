"""Build language model archives from pinned, verified upstream files."""

import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CACHE = ROOT / "build" / "voice"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fetch(url, spec):
    """Use the content digest as the cache key. Never use unverified bytes."""
    path = CACHE / spec["sha256"]
    if path.exists():
        if path.stat().st_size == spec["size"] and digest(path) == spec["sha256"]:
            return path
        raise ValueError(f"Corrupt cache entry, remove {path} and retry")
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        part = Path(tmp) / "download"
        subprocess.run([
            "curl", "--fail", "--silent", "--show-error", "--location",
            "--proto", "=https", "--retry", "3", "--max-time", "600",
            "--max-filesize", str(spec["size"]), "--output", str(part), url,
        ], check=True)
        if part.stat().st_size != spec["size"] or digest(part) != spec["sha256"]:
            raise ValueError(f"Unexpected size or SHA-256 for {url}")
        part.replace(path)
    return path


def notice(model):
    source = model["source"]
    if model["license"] == "CC-BY-4.0":
        source = source.replace("/resolve/", "/tree/")
        terms = "CC BY 4.0 — https://creativecommons.org/licenses/by/4.0/"
    elif model["license"] == "Apache-2.0":
        terms = (HERE / "tinyasr-LICENSE.txt").read_text(encoding="utf-8")
        terms += "\nSilero VAD\n" + (HERE / "silero-LICENSE.txt").read_text(encoding="utf-8")
        source += model["files"]["model.tzf"]["gzip"]
    else:
        raise ValueError("Missing license notice")
    return (f"{model['model']} ({model['name']}) by {model['author']}\n"
            f"{source}\nUpstream model files unchanged. Packaged for Indic Keyboard.\n\n{terms}\n")


def build_pack(lang, model, output, base_url):
    path = output / f"voice-{lang}.zip"
    # Stable timestamps, entry order and stored bytes keep checksums reproducible.
    with zipfile.ZipFile(path, "w") as archive:
        for name, spec in sorted(model["files"].items()):
            if Path(name).name != name or "\\" in name or name in ("", ".", "..", "NOTICE.txt"):
                raise ValueError(f"Invalid member {name}")
            source = spec.get("gzip", name)
            if Path(source).name != source or "\\" in source:
                raise ValueError(f"Invalid source {source}")
            src = fetch(model["source"] + source, spec)
            info = zipfile.ZipInfo(name)
            if "gzip" in spec:
                info.compress_type = zipfile.ZIP_DEFLATED
            with (gzip.open(src, "rb") if "gzip" in spec else src.open("rb")) as reader, archive.open(info, "w") as writer:
                shutil.copyfileobj(reader, writer, 1024 * 1024)
        archive.writestr(zipfile.ZipInfo("NOTICE.txt"), notice(model).encode("utf-8"))
    entry = dict(model, id=f"voice-{lang}", lang=lang, file=path.name,
                 size=path.stat().st_size, sha256=digest(path))
    if lang.startswith("tiny-"):
        # Keep legacy voice-en and voice-hi entries available to beta 1.
        entry["lang"] = lang.removeprefix("tiny-")
    if base_url:
        entry["url"] = f"{base_url.rstrip('/')}/{path.name}"
    print(f"{path.name} {entry['size']:,} bytes {entry['sha256']}", flush=True)
    return entry


def build_voices(dist, base_url):
    """Return the voice entries for the shared release index after all checks pass."""
    models = json.loads((HERE / "models.json").read_text(encoding="utf-8"))
    CACHE.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=dist) as tmp:
        stage = Path(tmp)
        entries = [build_pack(code, model, stage, base_url)
                   for code, model in sorted(models.items())]
        for entry in entries:
            (stage / entry["file"]).replace(dist / entry["file"])
    # Beta 1 validates the original IDs, formats and release URLs. Reuse published
    # v11 metadata without fetching or republishing superseded model archives.
    legacy = HERE / "beta1.json"
    entries.extend(json.loads(legacy.read_text(encoding="utf-8")))
    return entries
