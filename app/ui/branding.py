"""The InstaClean mark: an accent-green rounded square with a dark check and a sweep line.

Drawn in code from the design tokens, so the sidebar mark, the window icon and the
packaged ``assets/app.ico`` are always identical. ``python -m app.ui.branding`` regenerates
the icon files.
"""

from __future__ import annotations

import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

from app.ui.theme import T, asset_dir

ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)


def mark(size: int) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = float(size)
    pad = s * 0.04
    rect = QRectF(pad, pad, s - 2 * pad, s - 2 * pad)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(T.accent))
    p.drawRoundedRect(rect, s * 0.22, s * 0.22)
    pen = QPen(QColor(T.on_accent), max(1.6, s * 0.10))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    check = QPainterPath(QPointF(s * 0.27, s * 0.50))
    check.lineTo(QPointF(s * 0.43, s * 0.65))
    check.lineTo(QPointF(s * 0.73, s * 0.33))
    p.drawPath(check)
    if size >= 24:  # the "clean sweep" line only where it stays legible
        thin = QPen(QColor(T.on_accent), max(1.2, s * 0.06))
        thin.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(thin)
        p.drawLine(QPointF(s * 0.30, s * 0.78), QPointF(s * 0.70, s * 0.78))
    p.end()
    return pm


def app_icon() -> QIcon:
    ic = QIcon()
    for sz in ICO_SIZES:
        ic.addPixmap(mark(sz))
    return ic


def _png_bytes(pm: QPixmap) -> bytes:
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    pm.save(buf, "PNG")
    return bytes(buf.data().data())


def write_ico(path: Path) -> None:
    """Multi-resolution ICO with PNG-compressed entries (supported since Windows Vista)."""
    images = [(sz, _png_bytes(mark(sz))) for sz in ICO_SIZES]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, blobs = b"", b""
    for sz, data in images:
        dim = 0 if sz >= 256 else sz
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        blobs += data
    path.write_bytes(header + entries + blobs)


if __name__ == "__main__":
    from PySide6.QtGui import QGuiApplication

    _app = QGuiApplication([])
    out = asset_dir()
    write_ico(out / "app.ico")
    mark(512).save(str(out / "app.png"))
    print("wrote", out / "app.ico", "and", out / "app.png")
