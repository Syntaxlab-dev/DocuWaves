"""Takes out of an uploaded image what nobody meant to publish.

A photo from a phone carries where and when it was taken and with which
device; a screenshot tool may add the name of its user. None of that is
visible, all of it is served to whoever downloads the file. The metadata
blocks are cut out of the file as it is: no pixel changes, and no image
library is needed.

Kept are the colour profile and, for a JPEG, which way up it is -- without
that, a photo taken upright would lie on its side.
"""
import struct

_EXIF = b"Exif\0\0"
_PNG = b"\x89PNG\r\n\x1a\n"
_PNG_DROP = {b"eXIf", b"tEXt", b"zTXt", b"iTXt", b"tIME"}


def strip(data: bytes) -> bytes:
    """The image without its metadata; unchanged when it is another kind of
    file or not built the way it should be."""
    try:
        if data.startswith(b"\xff\xd8\xff"):
            return _jpeg(data)
        if data.startswith(_PNG):
            return _png(data)
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return _webp(data)
    except (struct.error, IndexError):
        pass
    return data


def _orientation(exif: bytes) -> int:
    """The orientation tag of an EXIF block (after "Exif\\0\\0"), 1 if none."""
    order = {b"II": "<", b"MM": ">"}.get(exif[:2])
    if order is None:
        return 1
    start = struct.unpack_from(order + "I", exif, 4)[0]
    for i in range(struct.unpack_from(order + "H", exif, start)[0]):
        tag, _kind, _count, value = struct.unpack_from(order + "HHIH", exif, start + 2 + 12 * i)
        if tag == 0x0112:
            return value if 1 <= value <= 8 else 1
    return 1


def _orientation_segment(value: int) -> bytes:
    tiff = b"MM\0\x2a" + struct.pack(">IHHHIHHI", 8, 1, 0x0112, 3, 1, value, 0, 0)
    body = _EXIF + tiff
    return b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body


def _jpeg(data: bytes) -> bytes:
    kept = []
    orientation = 1
    at = 2
    while data[at] == 0xFF:
        marker = data[at + 1]
        if marker == 0xFF:  # padding
            at += 1
            continue
        if marker == 0xDA:  # the picture itself, up to the end
            break
        length = struct.unpack_from(">H", data, at + 2)[0]
        segment = data[at : at + 2 + length]
        if length < 2 or len(segment) != 2 + length:
            return data
        body = segment[4:]
        if marker == 0xE1 and body.startswith(_EXIF):
            try:
                orientation = _orientation(body[len(_EXIF) :])
            except struct.error:
                orientation = 1
        # APP1 is EXIF and XMP, APP13 is Photoshop's, FE is a comment. The
        # colour profile is APP2, Adobe's colour transform APP14.
        elif marker not in (0xE1, 0xED, 0xFE):
            kept.append(segment)
        at += 2 + length
    else:
        return data
    picture = data[at:]
    # Phones append whole other files (a second picture, a video) after the
    # end marker, with metadata of their own.
    end = _jpeg_end(picture)
    head = b"\xff\xd8" + (_orientation_segment(orientation) if orientation != 1 else b"")
    return head + b"".join(kept) + picture[:end]


def _jpeg_end(picture: bytes) -> int:
    end = picture.find(b"\xff\xd9")
    # Inside the compressed picture an FF is always followed by 00 or a
    # restart marker, so the first end marker is the end.
    return end + 2 if end != -1 else len(picture)


def _png(data: bytes) -> bytes:
    out = [_PNG]
    at = len(_PNG)
    while at < len(data):
        length = struct.unpack_from(">I", data, at)[0]
        chunk = data[at : at + 12 + length]
        if len(chunk) != 12 + length:
            return data
        kind = chunk[4:8]
        if kind not in _PNG_DROP:
            out.append(chunk)
        at += 12 + length
        if kind == b"IEND":
            break
    return b"".join(out)


def _webp(data: bytes) -> bytes:
    out = []
    at = 12
    while at + 8 <= len(data):
        kind = data[at : at + 4]
        length = struct.unpack_from("<I", data, at + 4)[0]
        chunk = data[at : at + 8 + length + length % 2]
        if len(chunk) < 8 + length:
            return data
        if kind == b"VP8X":
            # Bits 2 and 3 announce the two chunks dropped below.
            chunk = chunk[:8] + bytes([chunk[8] & ~0x0C]) + chunk[9:]
        if kind not in (b"EXIF", b"XMP "):
            out.append(chunk)
        at += 8 + length + length % 2
    body = b"WEBP" + b"".join(out)
    return b"RIFF" + struct.pack("<I", len(body)) + body
