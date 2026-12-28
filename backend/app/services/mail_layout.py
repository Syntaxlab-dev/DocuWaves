"""The e-mails in the site's own look.

Made from the plain text of the same message, not written a second time: both
versions travel together, and two texts would soon say two things. The text's
shape is all it needs -- the first line is the heading, `- ` a list, `Label:
https://...` a button, everything after `-- ` the small print.

Inline styles and a table, because that is what mail programs understand. No
image and nothing loaded from anywhere: a message that reports back when it
is opened is not one to send to colleagues.
"""
import re
from html import escape

from app.services import site_branding

_ACCENT = "#0b63ce"
_LINK = re.compile(r"^([^:]{1,40}): (https?://\S+)$")
_FONT = "font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"


def _ink_on(colour: str) -> str:
    """Black or white, whichever reads better on it."""
    channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    return "#ffffff" if 1.05 / (luminance + 0.05) >= (luminance + 0.05) / 0.05 else "#000000"


def _accent(branding: dict) -> str:
    accent = branding.get("accent") or ""
    return accent if re.fullmatch(r"#[0-9a-fA-F]{6}", accent) else _ACCENT


def _blocks(lines: list[str], accent: str) -> str:
    out: list[str] = []
    items: list[str] = []

    def close_list() -> None:
        if items:
            out.append(f'<ul style="margin:4px 0 16px;padding-left:20px">{"".join(items)}</ul>')
            items.clear()

    for line in lines:
        if line.startswith("- "):
            items.append(f'<li style="margin:2px 0">{escape(line[2:])}</li>')
            continue
        close_list()
        link = _LINK.match(line)
        if link:
            out.append(
                f'<p style="margin:20px 0"><a href="{escape(link.group(2))}" style="display:inline-block;'
                f"padding:10px 18px;border-radius:8px;background:{accent};color:{_ink_on(accent)};"
                f'text-decoration:none;font-weight:600">{escape(link.group(1))}</a></p>'
            )
        elif line.strip():
            out.append(f'<p style="margin:0 0 8px">{escape(line)}</p>')
    close_list()
    return "".join(out)


def html(text: str) -> str:
    branding = site_branding.read_branding()
    accent = _accent(branding)
    body, _, footer = text.partition("\n-- \n")
    lines = body.strip().split("\n")
    small = f'<p style="margin:0;font-size:12px;color:#5b6472">{escape(footer.strip())}</p>' if footer.strip() else ""
    return (
        '<!doctype html><html><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width"><meta name="color-scheme" content="light"></head>'
        f'<body style="margin:0;padding:24px 12px;background:#f3f5f8;{_FONT}">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="max-width:560px;background:#ffffff;border-radius:12px">'
        f'<tr><td style="height:4px;background:{accent};border-radius:12px 12px 0 0;font-size:0">&nbsp;</td></tr>'
        '<tr><td style="padding:24px;font-size:15px;line-height:1.55;color:#17202e;overflow-wrap:anywhere">'
        f'<p style="margin:0 0 4px;font-size:13px;color:#5b6472">{escape(branding.get("name") or "DocuWaves")}</p>'
        f'<h1 style="margin:0 0 16px;font-size:19px;line-height:1.35">{escape(lines[0])}</h1>'
        f"{_blocks(lines[1:], accent)}</td></tr>"
        f'<tr><td style="padding:0 24px 20px">{small}</td></tr>'
        "</table></td></tr></table></body></html>"
    )
