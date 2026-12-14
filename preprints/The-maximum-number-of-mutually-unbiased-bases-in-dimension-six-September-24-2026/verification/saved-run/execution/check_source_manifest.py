#!/usr/bin/env python3
"""Check the distributed C++ sources against verification/code/extraction.json.

The manuscript states that extraction.json records the byte lengths and
SHA-256 digests of the seven mathematical source files, and that the packaged
copies match those bytes. This derived checker verifies that claim for the
restored tree. It reads the manifest and the source directory only; it does not
compile or run the programs, and it does not check the arithmetic claims of the
manuscript.
"""

import argparse
import hashlib
import json
from pathlib import Path
import sys


SOURCE_FILES = (
    "seed.cpp",
    "covout.cpp",
    "ub.cpp",
    "patchx.cpp",
    "atlas.cpp",
    "stageB.cpp",
    "stageC.cpp",
)
PROBE_FILE = "abi-fp-probe.cpp"
MANIFEST_FIELDS = {"file", "bytes", "sha256"}


def need(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def load_manifest(path):
    document = json.loads(path.read_text(encoding="utf-8"))
    need(type(document) is dict and set(document) == {"files"},
         "invalid extraction.json structure")
    entries = document["files"]
    need(type(entries) is list, "manifest files must be a list")
    manifest = {}
    for entry in entries:
        need(type(entry) is dict and set(entry) == MANIFEST_FIELDS,
             "invalid manifest entry")
        name = entry["file"]
        need(type(name) is str and name in SOURCE_FILES,
             f"unexpected manifest file: {name!r}")
        need(name not in manifest, f"duplicate manifest file: {name}")
        need(type(entry["bytes"]) is int and entry["bytes"] > 0,
             f"invalid byte length: {name}")
        checksum = entry["sha256"]
        need(type(checksum) is str and len(checksum) == 64
             and all(character in "0123456789abcdef" for character in checksum),
             f"invalid SHA-256 digest: {name}")
        manifest[name] = (entry["bytes"], checksum)
    missing = sorted(set(SOURCE_FILES) - set(manifest))
    extra = sorted(set(manifest) - set(SOURCE_FILES))
    need(not missing and not extra,
         f"manifest file set differs; missing={missing}, extra={extra}")
    return manifest


def matches(data, expected_bytes, expected_sha256):
    candidates = [(data, False)]
    converted = data.replace(b"\r\n", b"\n")
    if converted != data:
        candidates.append((converted, True))
    for candidate, crlf_normalized in candidates:
        if len(candidate) == expected_bytes and sha256(candidate) == expected_sha256:
            return crlf_normalized
    raise ValueError(f"source differs from manifest: bytes={len(data)} sha256={sha256(data)}")


def check(manifest_path, source_directory):
    manifest = load_manifest(manifest_path)
    need(source_directory.is_dir(), f"missing source directory: {source_directory}")
    actual_cpp = {
        path.name for path in source_directory.iterdir()
        if path.is_file() and path.suffix == ".cpp"
    }
    expected_cpp = set(SOURCE_FILES) | {PROBE_FILE}
    need(actual_cpp == expected_cpp,
         "source directory membership differs; "
         f"missing={sorted(expected_cpp - actual_cpp)}, "
         f"extra={sorted(actual_cpp - expected_cpp)}")
    crlf_normalized = []
    total_bytes = 0
    for name in SOURCE_FILES:
        expected_bytes, expected_sha256 = manifest[name]
        data = (source_directory / name).read_bytes()
        try:
            normalized = matches(data, expected_bytes, expected_sha256)
        except ValueError as error:
            raise ValueError(f"{name}: {error}") from error
        if normalized:
            crlf_normalized.append(name)
        total_bytes += expected_bytes
    return {
        "result": "PASS: distributed sources match extraction.json",
        "manifest": str(manifest_path),
        "source_directory": str(source_directory),
        "files": len(SOURCE_FILES),
        "bytes": total_bytes,
        "crlf_normalized": crlf_normalized,
        "scope": "Byte-length and SHA-256 comparison only; no compilation or arithmetic verification."
    }


def main():
    script_directory = Path(__file__).resolve().parent
    verification_directory = script_directory.parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest", type=Path,
        default=verification_directory / "code" / "extraction.json",
        help="manifest file (default: verification/code/extraction.json)"
    )
    parser.add_argument(
        "--sources", type=Path,
        default=verification_directory / "saved-run" / "compiled-build" / "source",
        help="source directory (default: saved-run/compiled-build/source)"
    )
    args = parser.parse_args()
    try:
        result = check(args.manifest, args.sources)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"result": "NOT ESTABLISHED", "error": str(error)}, indent=2))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
