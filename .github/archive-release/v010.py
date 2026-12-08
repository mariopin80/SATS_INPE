"""Assemble the pre-repack payload for the historical Go release."""

import sys
import zipfile
from pathlib import Path

root = Path(sys.argv[1])
launcher = Path(sys.argv[2])
target = Path(sys.argv[3])
archive_dir = Path(__file__).parent
notices = (root / "TERCEIROS.txt").read_text(encoding="utf-8-sig")
readme = (archive_dir / "LEIA-ME-v010.txt").read_text(encoding="utf-8-sig")
checksum = "4a2cce7ba24aae2d1e6e836094258607b9d198ea550103943c4e6a4a5d499003  SATS_Testbed.exe\n"

with zipfile.ZipFile(target, "w") as archive:
    archive.write(launcher, "SATS_Testbed.exe")
    archive.writestr("LEIA-ME.txt", readme.replace("\n", "\r\n").encode("utf-8-sig"))
    archive.writestr("TERCEIROS.txt", notices.replace("\n", "\r\n").encode("utf-8-sig"))
    archive.writestr("SHA256SUMS.txt", checksum.encode("ascii"))
