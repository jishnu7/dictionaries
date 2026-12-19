"""Build language model archives from pinned, verified upstream files."""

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
    elif model["license"] == "MIT":
        terms = (HERE / "moonshine-LICENSE.txt").read_text(encoding="utf-8")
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
            src = fetch(model["source"] + name, spec)
            with src.open("rb") as reader, archive.open(zipfile.ZipInfo(name), "w") as writer:
                shutil.copyfileobj(reader, writer, 1024 * 1024)
        archive.writestr(zipfile.ZipInfo("NOTICE.txt"), notice(model).encode("utf-8"))
    entry = dict(model, id=f"voice-{lang}", lang=lang, file=path.name,
                 size=path.stat().st_size, sha256=digest(path))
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
    return entries
