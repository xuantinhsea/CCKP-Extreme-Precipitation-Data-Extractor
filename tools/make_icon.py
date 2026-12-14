# -*- coding: utf-8 -*-
"""
Draw the CCKP Extractor application icon.

Design: a white raindrop on a blue-to-teal rounded tile. Inside the drop, three
rising bars (the last one orange) stand for "extremes increasing". At 24 px and
below the bars are left out so the icon stays crisp.

Output (in ../assets):
  app_icon.png  512 x 512 master
  app_icon.ico  16, 20, 24, 32, 40, 48, 64, 96, 128, 256 px (PNG-compressed entries)

Run:  python tools/make_icon.py
"""

import struct
import sys
from pathlib import Path

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QRadialGradient

ASSETS = Path(__file__).resolve().parent.parent / "assets"
ICO_SIZES = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]

BLUE_DARK = "#1e3a8a"
BLUE = "#2563eb"
TEAL = "#06b6d4"
BAR_BLUE = "#1d4ed8"
BAR_ORANGE = "#f97316"


def drop_path() -> QPainterPath:
    """Raindrop in a 256 x 256 design grid."""
    p = QPainterPath()
    p.moveTo(128, 28)
    p.cubicTo(QPointF(112, 58), QPointF(54, 106), QPointF(54, 152))
    p.arcTo(QRectF(54, 78, 148, 148), 180, 180)
    p.cubicTo(QPointF(202, 106), QPointF(144, 58), QPointF(128, 28))
    p.closeSubpath()
    return p


def draw_icon(size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 256.0, size / 256.0)
    small = size <= 24

    # tile
    margin = 6 if small else 10
    tile = QRectF(margin, margin, 256 - 2 * margin, 256 - 2 * margin)
    grad = QLinearGradient(tile.topLeft(), tile.bottomRight())
    grad.setColorAt(0.0, QColor(BLUE_DARK))
    grad.setColorAt(0.55, QColor(BLUE))
    grad.setColorAt(1.0, QColor(TEAL))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(grad)
    radius = 44 if small else 54
    p.drawRoundedRect(tile, radius, radius)

    # soft light from the top-left
    if not small:
        glow = QRadialGradient(QPointF(70, 50), 170)
        glow.setColorAt(0.0, QColor(255, 255, 255, 46))
        glow.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setBrush(glow)
        p.drawRoundedRect(tile, radius, radius)

    # drop with a subtle shadow
    drop = drop_path()
    if not small:
        p.save()
        p.translate(0, 5)
        p.setBrush(QColor(15, 23, 42, 55))
        p.drawPath(drop)
        p.restore()
    p.setBrush(QColor("#ffffff"))
    p.drawPath(drop)

    # rising bars inside the drop
    if not small:
        base = 198
        width, gap = 19, 9
        heights = [(30, BAR_BLUE), (52, BAR_BLUE), (80, BAR_ORANGE)]
        x = 128 - (3 * width + 2 * gap) / 2
        for h, color in heights:
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(x, base - h, width, h), 4, 4)
            x += width + gap

    p.end()
    return img


def png_bytes(img: QImage) -> bytes:
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(data)


def write_ico(path: Path, sizes) -> None:
    """ICO with PNG-compressed images (supported since Windows Vista)."""
    images = [(s, png_bytes(draw_icon(s))) for s in sizes]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = len(header) + 16 * len(images)
    entries, blobs = b"", b""
    for s, blob in images:
        dim = 0 if s >= 256 else s
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
        blobs += blob
    path.write_bytes(header + entries + blobs)


def main() -> int:
    ASSETS.mkdir(parents=True, exist_ok=True)
    draw_icon(512).save(str(ASSETS / "app_icon.png"))
    write_ico(ASSETS / "app_icon.ico", ICO_SIZES)
    preview = QImage(16 + 24 + 32 + 48 + 64 + 128 + 7 * 16, 160, QImage.Format.Format_ARGB32)
    preview.fill(QColor("#f4f6f9"))
    p = QPainter(preview)
    x = 8
    for s in (16, 24, 32, 48, 64, 128):
        p.drawImage(x, 150 - s, draw_icon(s))
        x += s + 16
    p.end()
    preview.save(str(ASSETS / "app_icon_sizes_preview.png"))
    print(f"Wrote {ASSETS / 'app_icon.png'} and {ASSETS / 'app_icon.ico'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
