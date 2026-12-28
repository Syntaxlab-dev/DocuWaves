"""Image sizes in the page response (services/image_sizes.py)."""
import struct

import pytest

from app.services import content_assets, image_sizes, link_check


def _png(width, height):
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", width, height)


def _jpeg(width, height):
    # An EXIF block longer than the first read, then the frame.
    exif = b"\xff\xe1" + struct.pack(">H", 6002) + b"\0" * 6000
    return b"\xff\xd8" + exif + b"\xff\xc0" + struct.pack(">HBHH", 17, 8, height, width) + b"\0" * 10


def _webp(kind, body):
    return b"RIFF\0\0\0\0WEBP" + kind + b"\0\0\0\0" + body


FILES = {
    "a.png": (_png(640, 480), (640, 480)),
    "a.jpg": (_jpeg(300, 200), (300, 200)),
    "a.gif": (b"GIF89a" + struct.pack("<HH", 12, 34), (12, 34)),
    "x.webp": (_webp(b"VP8X", b"\0\0\0\0" + (99).to_bytes(3, "little") + (49).to_bytes(3, "little")), (100, 50)),
    "l.webp": (_webp(b"VP8L", b"\x2f" + (99 | 49 << 14).to_bytes(4, "little")), (100, 50)),
    "y.webp": (_webp(b"VP8 ", b"\0\0\0\x9d\x01\x2a" + struct.pack("<HH", 100, 50)), (100, 50)),
    "a.svg": (b'<?xml version="1.0"?><svg width="24px" height="16.4" viewBox="0 0 1 1">', (24, 16)),
    "fluid.svg": (b'<svg width="100%" height="10" viewBox="0 0 1 1">', None),
    "box.svg": (b'<svg viewBox="0 0 10 10">', None),
    "short.jpg": (b"\xff\xd8\xff\xe1\x00\x01", None),
    "cut.jpg": (b"\xff\xd8\xff\xe1\xff\xff", None),
    "empty.png": (b"", None),
}


@pytest.mark.parametrize("name", FILES)
def test_sizes_from_the_header(tmp_path, name):
    data, size = FILES[name]
    path = tmp_path / name
    path.write_bytes(data)
    assert image_sizes.size_of(path) == size


def test_a_replaced_file_is_read_again(tmp_path):
    path = tmp_path / "a.png"
    path.write_bytes(_png(1, 1))
    assert image_sizes.size_of(path) == (1, 1)
    path.write_bytes(_png(2, 2) + b"more")
    assert image_sizes.size_of(path) == (2, 2)


def test_paths_as_the_page_writes_them(tmp_path, monkeypatch):
    monkeypatch.setattr(content_assets, "content_root", lambda: tmp_path)
    assets = tmp_path / "docs" / "v1" / "assets"
    assets.mkdir(parents=True)
    (assets / "my shot.png").write_bytes(_png(10, 20))
    (tmp_path / "other.png").write_bytes(_png(9, 9))
    markdown = (
        "![A](../assets/my%20shot.png?v=2) ![A](../assets/gone.png) ![B](https://example.com/x.png)\n"
        "![C](../../../other.png) ![D](/api/x.png)\n"
    )
    assert image_sizes.for_page(markdown, "docs", "v1", "guide") == {"../assets/my%20shot.png?v=2": (10, 20)}


def test_a_link_to_a_passage_is_not_a_missing_section():
    page = {"slug": "start", "version": "", "language": "", "markdown_content": "## Setup"}
    args = ({"slug": "docs"}, {"slug": "guide"}, page)
    assert link_check.Checker().check("#text=some%20words", *args) is None
    assert "no section" in link_check.Checker().check("#nowhere", *args)["reason"]
