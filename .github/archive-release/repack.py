"""Recreate historical SATS ZIPs with their original members and metadata."""

import argparse
import hashlib
import json
import shutil
import tempfile
import zipfile
import zlib
from pathlib import Path


def restore(version, source, target):
    manifest = json.loads(Path(__file__).with_name("manifest.json").read_text(encoding="utf-8"))
    metadata = manifest[version]
    if zlib.ZLIB_RUNTIME_VERSION != "1.3.2":
        raise ValueError(f"Expected zlib 1.3.2, found {zlib.ZLIB_RUNTIME_VERSION}")

    with tempfile.TemporaryDirectory(dir=target.parent) as temporary:
        candidate = Path(temporary) / target.name
        with zipfile.ZipFile(source) as old, zipfile.ZipFile(candidate, "w") as archive:
            for member in metadata["files"]:
                name = member["name"]
                info = zipfile.ZipInfo(name, tuple(member["time"]))
                info.external_attr = member["attributes"]
                archive.writestr(info, old.read(name), compress_type=zipfile.ZIP_DEFLATED, compresslevel=8)
        with candidate.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != metadata["sha256"]:
            raise ValueError(f"SHA-256 mismatch for {version}: {actual}")
        shutil.move(candidate, target)
    print(f"{actual}  {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", choices=("0.1.0", "0.1.1"))
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    restore(args.version, args.source, args.target)
