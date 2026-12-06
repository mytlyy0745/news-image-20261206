#!/usr/bin/env python3
"""news-image-20261206: ship the 6 December 2026 world-news front page.

The entry is a single pre-rendered PNG (a newspaper front page called
"THE WORLD TODAY" for Sunday 6 December 2026) that lives next to this
script as entry.png. This program does no drawing and no networking: it
checks the bundled image against the competition's hard limits, copies
it byte for byte to $MAKEFUN_OUTPUT_DIR/entry.png, reads the copy back,
and prints a short report proving the copy is identical.

Why check so strictly? The gate rejects anything that is not a whole
PNG of exactly 1024x1024 pixels and at most 1 MiB, and the harness runs
this program twice and demands both runs produce the same bytes. A
plain copy of a file that already passes every check is deterministic
by construction, but the checks below still run first so a damaged or
wrong-sized entry.png fails loudly here instead of at the gate.

Only the Python standard library is used.
"""

import hashlib
import os
import struct
import sys
import zlib

# --- limits from the competition rules ------------------------------------
IMAGE_NAME = "entry.png"
MAX_SIZE = 1024 * 1024          # 1 MiB
SIDE = 1024                     # the image must be exactly 1024x1024
MAX_CHUNK_COUNT = 4096          # sanity cap; a real front page has a handful

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
# The CRC a correct IEND chunk always carries (length 0, no data).
IEND_CRC = 0xAE426082

# (colour type -> allowed bit depths), straight from the PNG spec.
DEPTHS_BY_COLOUR_TYPE = {
    0: (1, 2, 4, 8, 16),   # greyscale
    2: (8, 16),            # truecolour
    3: (1, 2, 4, 8),       # indexed colour
    4: (8, 16),            # greyscale + alpha
    6: (8, 16),            # truecolour + alpha
}


def die(reason):
    """Abort with a clear message on stderr and a non-zero exit."""
    print(f"error: {reason}", file=sys.stderr)
    sys.exit(1)


def check_magic(blob):
    if len(blob) < 8:
        die(f"entry.png is {len(blob)} bytes, too short to be a PNG")
    if blob[:8] != PNG_MAGIC:
        die(f"entry.png does not start with the PNG signature: {blob[:8]!r}")


def check_ihdr(blob):
    """Read the IHDR and enforce the exact 1024x1024 size requirement."""
    if len(blob) < 33 or blob[12:16] != b"IHDR":
        die("entry.png has no IHDR chunk where the first chunk belongs")
    width, height = struct.unpack(">II", blob[16:24])
    if (width, height) != (SIDE, SIDE):
        die(f"entry.png is {width}x{height}, must be {SIDE}x{SIDE}")
    depth, colour = blob[24], blob[25]
    allowed = DEPTHS_BY_COLOUR_TYPE.get(colour)
    if allowed is None or depth not in allowed:
        die(f"entry.png has an invalid IHDR pair: colour {colour}, depth {depth}")
    return width, height


def walk_chunks(blob):
    """Walk every chunk, verifying each CRC, and demand a clean IEND end.

    Returns the ordered [(type, length)] list for the final report.
    """
    seen = []
    seen_idat = False  # a PNG with no IDAT chunk carries no image data
    pos = 8
    while pos < len(blob):
        if len(blob) - pos < 12:
            die("entry.png ends with a truncated chunk header")
        size, kind = struct.unpack(">I4s", blob[pos:pos + 8])
        if kind == b"IDAT":
            seen_idat = True
        if pos + 12 + size > len(blob):
            die(f"entry.png chunk {kind!r} runs past the end of the file")
        (stored,) = struct.unpack(">I", blob[pos + 8 + size:pos + 12 + size])
        computed = zlib.crc32(blob[pos + 4:pos + 8 + size]) & 0xFFFFFFFF
        if stored != computed:
            die(
                f"entry.png chunk {kind!r} fails its CRC: "
                f"stored {stored:#010x}, computed {computed:#010x}"
            )
        seen.append((kind.decode("latin-1"), size))
        if len(seen) > MAX_CHUNK_COUNT:
            die(f"entry.png has more than {MAX_CHUNK_COUNT} chunks")
        if kind == b"IEND":
            if size != 0:
                die(f"entry.png IEND chunk carries {size} bytes, must carry 0")
            if stored != IEND_CRC:
                die(f"entry.png IEND chunk has the wrong CRC: {stored:#010x}")
            if not seen_idat:
                die("entry.png has no IDAT chunk (no image data)")
            if pos + 12 != len(blob):
                die("entry.png has bytes after its IEND chunk")
            return seen
        pos += 12 + size
    die("entry.png has no IEND chunk")


def validate(blob):
    """Run every check; return (width, height, chunk list) on success."""
    if len(blob) > MAX_SIZE:
        die(f"entry.png is {len(blob)} bytes, over the {MAX_SIZE}-byte limit")
    check_magic(blob)
    width, height = check_ihdr(blob)
    chunks = walk_chunks(blob)
    return width, height, chunks


def report(destination, blob, width, height, chunks):
    digest = hashlib.sha256(blob).hexdigest()
    print("verification summary:")
    print(f"  file:       {destination}")
    print(f"  dimensions: {width}x{height}")
    print(f"  size:       {len(blob)} bytes")
    print(f"  sha256:     {digest}")
    print("  signature:  OK (PNG)")
    print("  IEND:       OK (clean ending, nothing after it)")
    print(f"  chunks:     {len(chunks)} chunks, every CRC OK")
    for kind, size in chunks:
        print(f"    {kind} {size} bytes")


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, IMAGE_NAME), "rb") as handle:
        blob = handle.read()

    width, height, chunks = validate(blob)

    out_dir = (
        os.environ.get("MAKEFUN_OUTPUT_DIR")
        or os.environ.get("OUTPUT_DIR")
        or "/output"
    )
    os.makedirs(out_dir, exist_ok=True)
    destination = os.path.join(out_dir, IMAGE_NAME)
    with open(destination, "wb") as handle:
        handle.write(blob)

    # Read the copy back and insist it matches the source byte for byte.
    with open(destination, "rb") as handle:
        written = handle.read()
    if written != blob:
        die("read-back mismatch: the written entry.png differs from the source")

    report(destination, blob, width, height, chunks)


if __name__ == "__main__":
    main()
