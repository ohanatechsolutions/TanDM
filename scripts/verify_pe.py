"""Read and validate PE/COFF headers without executing the submitted binary."""
from __future__ import annotations

import argparse
import hashlib
import struct
from pathlib import Path


def inspect_pe(path: Path) -> tuple[str, int, str]:
    if not path.is_file():
        raise ValueError("Windows binary not found")
    size = path.stat().st_size
    if size < 100_000:
        raise ValueError("Windows executable is unexpectedly small")
    with path.open("rb") as f:
        header = f.read(64)
        if len(header) != 64 or header[:2] != b"MZ":
            raise ValueError("Not a genuine MZ executable")
        pe_offset = struct.unpack_from("<I", header, 0x3c)[0]
        if pe_offset < 64 or pe_offset > 8 * 1024 * 1024:
            raise ValueError("Invalid PE header offset")
        f.seek(pe_offset)
        if f.read(4) != b"PE\x00\x00":
            raise ValueError("Not a genuine PE executable")
        machine = struct.unpack("<H", f.read(2))[0]
    if machine != 0x8664:
        raise ValueError(f"Expected Windows x64, observed machine 0x{machine:04x}")
    hasher = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            hasher.update(chunk)
    return ("PE32+/x64", size, hasher.hexdigest())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("executable", type=Path)
    parser.add_argument("--hash-file", type=Path)
    args = parser.parse_args()
    architecture, size, digest = inspect_pe(args.executable)
    print(f"Verified: {architecture}, {size} bytes, SHA-256 {digest}")
    if args.hash_file:
        args.hash_file.write_text(f"{digest}  {args.executable.name}\n", encoding="ascii")


if __name__ == "__main__":
    main()