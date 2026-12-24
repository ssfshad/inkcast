"""The phone camera on top of everything on the PC screen: in a frame (circle, square...), or only the person.

The camera window (wificam.py) makes the finished RGBA pictures, already cut to their shape, and sends them here;
this shows them in a borderless, see-through window that stays on top.
Drag to move (it lines up with the edges and corners), scroll to resize, double-click or right-click to put it away.
"""
import json
import os
import struct
import sys

from PySide6.QtCore import QObject, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPen
from PySide6.QtWidgets import QMenu, QWidget

SMALLEST, LARGEST = 0.08, 1.0       # height, as a part of the screen
SNAP = 28                           # this close to an edge, it lines up with it
ROOM = 0.5                          # see-through room around the picture, as a part of its height: blasts go over the edge
GAP = {"frame": 24, "cut": 0}       # space left at the edge: a person without a background stands on it
MAX_SIDE = 2000                     # largest picture accepted, in pixels


def decode(data):
    """Width and height (2 bytes each), 1 = in a frame, 1 = with room for a blast around it
    (half its height on each side), 2 unused bytes, RGBA pixels -> (QImage, kind, blast), or None."""
    if len(data) < 8:
        return None
    w, h, framed, blast = struct.unpack_from("<HHBB", data)
    if not (0 < w <= MAX_SIDE and 0 < h <= MAX_SIDE) or len(data) != 8 + w * h * 4:
        return None
    pixels = bytes(data[8:])        # has to live until convertToFormat has made its own copy
    img = QImage(pixels, w, h, w * 4, QImage.Format_RGBA8888).convertToFormat(QImage.Format_ARGB32_Premultiplied)
    return img, "frame" if framed else "cut", bool(blast)


def put_on_top(widget):
    """Above the other windows that also stay on top, without taking the focus."""
    if sys.platform == "win32":
        import ctypes
        # HWND_TOPMOST, keep size and place, don't activate
        ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(int(widget.winId())), ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0213)
    else:
        widget.raise_()


class FloatingCamera(QWidget):
    """show_frame(), stop() may be called from any thread."""
    _wake = Signal()

    def __init__(self, folder, on_close, on_height, restack):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle("InkCast Camera")
        self.setCursor(Qt.SizeAllCursor)
        self.file = os.path.join(folder, "camera-float.json")
        self.on_close, self.on_height, self.restack = on_close, on_height, restack
        self.img = None
        self.blast = False
        self.shape = 1.0            # width / height of the picture itself
        self.next = None            # newest picture that isn't on screen yet: older ones are skipped
        self.waiting = False
        self.grab = None
        self.hover = False
        self.kind = "frame"
        # height as a part of the screen, and the middle of the bottom edge; remembered for each kind
        self.places = {"frame": [0.3, None], "cut": [0.45, None]}
        try:
            with open(self.file, encoding="utf-8") as f:
                d = json.load(f)
            for k in self.places:
                if k in d:
                    part, x, y = (float(n) for n in d[k])
                    self.places[k] = [min(LARGEST, max(SMALLEST, part)), QPointF(x, y)]
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        self._wake.connect(self._update)

    @property
    def part(self):
        return self.places[self.kind][0]

    @part.setter
    def part(self, v):
        self.places[self.kind][0] = v

    @property
    def spot(self):
        return self.places[self.kind][1]

    @spot.setter
    def spot(self, v):
        self.places[self.kind][1] = v

    # ---- from the server thread
    def show_frame(self, data):
        self.next = data
        if not self.waiting:
            self.waiting = True
            self._wake.emit()

    def stop(self):
        self.next = b""
        if not self.waiting:
            self.waiting = True
            self._wake.emit()

    # ---- on the GUI thread
    def _update(self):
        self.waiting = False
        data, self.next = self.next, None
        if data is None:
            return
        if not data:
            self.hide()
            self.img = None
            return
        got = decode(data)
        if got is None:
            return
        img, kind, blast = got
        h = img.height() / (1 + 2 * ROOM) if blast else img.height()
        shape = (img.width() - (2 * ROOM * h if blast else 0)) / h
        moved = self.img is None or kind != self.kind or abs(self.shape - shape) > 0.01
        everything = blast or self.blast
        self.img, self.blast, self.shape = img, blast, shape
        if moved:
            self.grab = None
            self.kind = kind
            self._place()
            self._tell_height()
        if not self.isVisible():
            self.show()
            self.restack()
            everything = True
        if everything or moved:
            self.update()
        else:
            self.update(self.picture().toAlignedRect())

    def picture(self):
        """Where the picture is in this window; around it is only room for blasts."""
        h = self.height() / (1 + 2 * ROOM)
        return QRectF(self.rect()).adjusted(ROOM * h, ROOM * h, -ROOM * h, -ROOM * h)

    def _screen(self):
        s = QGuiApplication.screenAt((self.spot - QPointF(0, self.picture().height() / 2 if self.isVisible() else 40)).toPoint()) if self.spot else None
        return s or (self.screen() if self.isVisible() else None) or QGuiApplication.primaryScreen()

    def _place(self, snap=False):
        area = self._screen().availableGeometry()
        gap = GAP[self.kind]
        h = area.height() * self.part
        w = h * self.shape
        if self.spot is None:
            self.spot = QPointF(area.x() + area.width() - gap - w / 2, area.y() + area.height() - gap)
        if snap:
            x, y = self.spot.x(), self.spot.y()
            # with and without the taskbar: a full-screen slide show covers it
            both = (area, self._screen().geometry())
            sides = [e for a in both for e in (a.x() + gap + w / 2, a.x() + a.width() - gap - w / 2)]
            ends = [e for a in both for e in (a.y() + gap + h, a.y() + a.height() - gap)]
            near = min(sides, key=lambda e: abs(x - e))
            x = near if abs(x - near) < SNAP else x
            near = min(ends, key=lambda e: abs(y - e))
            y = near if abs(y - near) < SNAP else y
            self.spot = QPointF(x, y)
        # always leave a piece on the screen to hold on to
        x = min(area.right() - 40 + w / 2, max(area.left() + 40 - w / 2, self.spot.x()))
        y = min(area.bottom() + 1 + h * 0.6, max(area.top() + 40, self.spot.y()))
        self.spot = QPointF(x, y)
        room = round(h * ROOM)
        self.setGeometry(QRect(round(x - w / 2) - room, round(self.spot.y() - h) - room, round(w) + 2 * room, round(h) + 2 * room))

    def _tell_height(self):
        self.on_height(round(self.picture().height() * self.devicePixelRatioF()))

    def _save(self):
        try:
            with open(self.file, "w", encoding="utf-8") as f:
                json.dump({k: [round(part, 4), round(at.x()), round(at.y())] for k, (part, at) in self.places.items() if at}, f)
        except OSError:
            pass

    def put_away(self):
        self.hide()
        self.img = None
        self.on_close()

    def paintEvent(self, _e):
        if self.img is None:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.SmoothPixmapTransform | QPainter.Antialiasing)
        box = self.picture()
        p.drawImage(QRectF(self.rect()) if self.blast else box, self.img)
        if self.hover and not self.blast:
            p.setPen(QPen(QColor(255, 214, 10), 2))
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 10, 10)
            p.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
            text = "Drag to move  ·  Scroll to resize  ·  Double-click to hide"
            if p.fontMetrics().horizontalAdvance(text) + 40 > box.width():
                text = "Drag  ·  Scroll"
            w = p.fontMetrics().horizontalAdvance(text) + 24
            box = QRectF((self.width() - w) / 2, box.y() + 8, w, 26)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(28, 28, 30, 225))
            p.drawRoundedRect(box, 13, 13)
            p.setPen(QColor("white"))
            p.drawText(box, Qt.AlignCenter, text)
        p.end()

    def enterEvent(self, _e):
        self.hover = True
        self.update()

    def leaveEvent(self, _e):
        self.hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.grab = (e.globalPosition(), QPointF(self.spot))

    def mouseMoveEvent(self, e):
        if self.grab and self.img is not None:
            self.spot = self.grab[1] + e.globalPosition() - self.grab[0]
            self._place(snap=True)

    def mouseReleaseEvent(self, _e):
        if self.grab:
            self.grab = None
            self._save()
            self.restack()

    def wheelEvent(self, e):
        if self.img is None or not e.angleDelta().y():
            return
        self.part = min(LARGEST, max(SMALLEST, self.part * 1.07 ** (e.angleDelta().y() / 120)))
        self._place()
        self._tell_height()
        self._save()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.grab = None
            self.put_away()

    def contextMenuEvent(self, e):
        menu = QMenu()
        menu.addAction("Hide me", self.put_away)
        menu.exec(e.globalPos())
