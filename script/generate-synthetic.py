#!/usr/bin/env python3
"""Generate the synthetic CGM binary-encoding corpus, byte-exactly, and
emit the expectations manifest alongside it.

The CGM binary element framing (ISO/IEC 8632-3): every element begins
with a two-octet header word — the top two bits the element class, the
next six bits the element identifier, the low octet the parameter-list
length. A length that is even and no greater than 254 uses the short
form; otherwise the low octet holds 0xFF and the next two octets hold
the big-endian length. An odd-length parameter list is followed by one
pad octet so the next element begins on an even boundary; the pad octet
is not counted in the declared length.

Run from the repository root:  python3 script/generate-synthetic.py
"""
import hashlib
import json
import pathlib
import struct

ROOT = pathlib.Path(__file__).resolve().parent.parent
SYNTHETIC = ROOT / "corpus" / "synthetic"

CLASS_DELIMITER = 0b00
CLASS_METAFILE_DESCRIPTOR = 0b01
CLASS_PICTURE_DESCRIPTOR = 0b10
CLASS_CONTROL = 0b11


def header(class_bits: int, ident: int, length: int) -> bytes:
    first = (class_bits << 6) | (ident & 0x3F)
    if length <= 254 and length % 2 == 0:
        return struct.pack(">BB", first, length)
    return struct.pack(">BBH", first, 0xFF, length)


def element(class_bits: int, ident: int, params: bytes = b"") -> bytes:
    out = header(class_bits, ident, len(params)) + params
    if len(params) % 2 == 1:
        out += b"\x00"  # the pad octet
    return out


def delimiter(ident: int, params: bytes = b"") -> bytes:
    return element(CLASS_DELIMITER, ident, params)


def metafile_descriptor(ident: int, params: bytes = b"") -> bytes:
    return element(CLASS_METAFILE_DESCRIPTOR, ident, params)


def picture_descriptor(ident: int, params: bytes = b"") -> bytes:
    return element(CLASS_PICTURE_DESCRIPTOR, ident, params)


def control(ident: int, params: bytes = b"") -> bytes:
    return element(CLASS_CONTROL, ident, params)


FIXTURES = {}


# A full well-formed picture: delimiters, descriptors, control, payload.
FIXTURES["minimal-picture.cgm"] = (
    delimiter(0x01)  # BEGIN METAFILE
    + metafile_descriptor(0x02, b"\x00\x01")  # VERSION
    + delimiter(0x03)  # BEGIN PICTURE BODY
    + control(0x2A, b"\x00\x01\x00\x02")  # a control with parameters
    + delimiter(0x04)  # END PICTURE
    + delimiter(0x05)  # END METAFILE
)

# Every odd-length parameter list carries one pad octet.
FIXTURES["odd-length-params.cgm"] = (
    metafile_descriptor(0x02, b"\x00\x01")
    + control(0x21, b"\xAA\xBB\xCC")  # three bytes + one pad octet
    + control(0x22, b"\xDD")
)

# Long-form headers: lengths of 255, 256, and a padded odd length.
FIXTURES["long-form-headers.cgm"] = (
    metafile_descriptor(0x02, b"\x00\x01")
    + element(CLASS_CONTROL, 0x2B, bytes(range(255)))
    + element(CLASS_CONTROL, 0x2C, bytes(256))
    + element(CLASS_CONTROL, 0x2D, bytes(257))
)

# A name precision switch followed by string parameters (edge: wide data).
FIXTURES["precision-switches.cgm"] = (
    delimiter(0x01)
    + metafile_descriptor(0x06, b"\x00\x02")  # INTEGER PRECISION, 2 octets
    + metafile_descriptor(0x07, b"\x00\x01\x80\x00")  # REAL PRECISION
    + picture_descriptor(0x03, b"\x00\x00\x00\x01")  # SCALING MODE
    + delimiter(0x05)
)

INVALID = {
    "truncated-header.cgm",
    "truncated-parameters.cgm",
    "truncated-long-form.cgm",
}

# (invalid) The stream ends in the middle of an element header.
FIXTURES["truncated-header.cgm"] = b"\x00"

# (invalid) The declared parameter list runs past the end of the stream.
FIXTURES["truncated-parameters.cgm"] = struct.pack(">BB", 0b01 << 6 | 0x02, 8) + b"\x00\x01"

# (invalid) A long-form header missing its length word.
FIXTURES["truncated-long-form.cgm"] = struct.pack(">BB", 0b11 << 6 | 0x21, 0xFF) + b"\x01"


def main() -> None:
    SYNTHETIC.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema": 1,
        "suite": "cgm-testsuite",
        "oracle": {"engine": "cgm-rs", "framing": "ISO/IEC 8632-3 element framing"},
        "fixtures": {},
    }
    for name, content in sorted(FIXTURES.items()):
        (SYNTHETIC / name).write_bytes(content)
        valid = name not in INVALID
        entry = {
            "sha256": hashlib.sha256(content).hexdigest(),
            "size": len(content),
            "status": "ok" if valid else "error",
        }
        if valid:
            # Every generated stream is a whole number of elements; the
            # framing walks to the end without residue.
            entry["elements"] = count_elements(content)
        else:
            entry["error"] = "typed parse error"
        manifest["fixtures"][f"synthetic/{name}"] = entry
    pathlib.Path("expectations/manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"wrote {len(FIXTURES)} synthetic fixtures and the manifest")


def count_elements(content: bytes) -> int:
    """Walk the framing, counting elements (the generator's own oracle)."""
    count = 0
    cursor = 0
    while cursor < len(content):
        first, second = content[cursor], content[cursor + 1]
        if second == 0xFF:
            length = struct.unpack(">H", content[cursor + 2 : cursor + 4])[0]
            cursor += 4
        else:
            length = second
            cursor += 2
        cursor += length + (length % 2)
        count += 1
    return count


if __name__ == "__main__":
    main()
