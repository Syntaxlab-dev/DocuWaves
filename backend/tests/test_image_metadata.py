"""Uploads lose their metadata and nothing else."""
import struct
import zlib

import pytest

from app.services import image_metadata

GPS = b"GPS 52.5200 13.4050"


def exif(orientation: int) -> bytes:
    return b"Exif\0\0II\x2a\0" + struct.pack("<IHHHIHHI", 8, 1, 0x0112, 3, 1, orientation, 0, 0) + GPS


def segment(marker: int, body: bytes) -> bytes:
    return bytes([0xFF, marker]) + struct.pack(">H", len(body) + 2) + body


SCAN = segment(0xDA, b"\x01\x01\0\0\x3f\0") + b"\x12\xff\0\x34\xff\xd9"
PROFILE = segment(0xE2, b"ICC_PROFILE\0colours")


def test_jpeg_keeps_its_picture_and_colours():
    data = b"\xff\xd8" + segment(0xE0, b"JFIF\0") + segment(0xE1, exif(1)) + segment(0xE1, b"http://ns.adobe.com/xap/1.0/\0" + GPS)
    data += segment(0xFE, b"by Anna") + PROFILE + SCAN
    assert image_metadata.strip(data + b"trailer" + GPS) == b"\xff\xd8" + segment(0xE0, b"JFIF\0") + PROFILE + SCAN


def test_a_photo_taken_upright_stays_upright():
    out = image_metadata.strip(b"\xff\xd8" + segment(0xE1, exif(6)) + SCAN)
    assert GPS not in out
    body = out[6:]
    assert body.startswith(b"Exif\0\0")
    assert image_metadata._orientation(body[6:]) == 6


def chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def test_png():
    head, end = chunk(b"IHDR", b"x" * 13), chunk(b"IDAT", b"pixels") + chunk(b"IEND", b"")
    start = b"\x89PNG\r\n\x1a\n"
    data = start + head + chunk(b"tEXt", b"Author\0Anna") + chunk(b"eXIf", GPS) + end
    assert image_metadata.strip(data) == start + head + end


def riff(*chunks: bytes) -> bytes:
    body = b"WEBP" + b"".join(chunks)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def webp_chunk(kind: bytes, body: bytes) -> bytes:
    return kind + struct.pack("<I", len(body)) + body + b"\0" * (len(body) % 2)


def test_webp_no_longer_announces_what_is_gone():
    picture = webp_chunk(b"VP8 ", b"pixel")
    data = riff(webp_chunk(b"VP8X", b"\x1c" + b"\0" * 9), picture, webp_chunk(b"EXIF", GPS), webp_chunk(b"XMP ", GPS))
    assert image_metadata.strip(data) == riff(webp_chunk(b"VP8X", b"\x10" + b"\0" * 9), picture)


@pytest.mark.parametrize("data", [b"", b"<svg/>", b"\xff\xd8\xff\xe1\xff", b"\x89PNG\r\n\x1a\n\0\0\1", b"GIF89a"])
def test_anything_odd_is_left_as_it_is(data):
    assert image_metadata.strip(data) == data
