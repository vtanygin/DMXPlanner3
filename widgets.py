"""Small shared GUI helpers: colour preview logic and swatch widgets."""
from __future__ import annotations

from PySide6.QtCore import Qt, QSize, QRectF
from PySide6.QtGui import QColor, QPainter, QPixmap, QIcon, QPen, QBrush
from PySide6.QtWidgets import QWidget, QHBoxLayout, QSizePolicy

from model import Show, Scene, Light, Profile

# Approximate RGB that each colour role contributes at full value.
ROLE_COLORS = {
    "Red": (255, 0, 0),
    "Green": (0, 255, 0),
    "Blue": (0, 0, 255),
    "White": (255, 255, 255),
    "Amber": (255, 170, 0),
    "UV": (110, 0, 255),
}


def preview_color(profile: Profile | None, values: dict[int, int]) -> QColor | None:
    """Rough colour of a light given its channel values.
    Returns None if the profile has no colour channels (can't preview)."""
    if profile is None:
        return None
    r = g = b = 0.0
    has_color = False
    dimmer = None
    for i, ch in enumerate(profile.channels, start=1):
        v = values.get(i, 0) / 255.0
        if ch.role in ROLE_COLORS:
            has_color = True
            cr, cg, cb = ROLE_COLORS[ch.role]
            r += cr * v
            g += cg * v
            b += cb * v
        elif ch.role == "Dimmer":
            dimmer = v if dimmer is None else dimmer * v
    if not has_color:
        return None
    if dimmer is not None:
        r, g, b = r * dimmer, g * dimmer, b * dimmer
    return QColor(min(255, int(r)), min(255, int(g)), min(255, int(b)))


def light_color(show: Show, scene: Scene, light: Light) -> QColor | None:
    return preview_color(show.profile(light.profile_id),
                         scene.light_values(light.id))


def scene_strip_pixmap(show: Show, scene: Scene, w: int = 64, h: int = 12) -> QPixmap:
    """A thin strip with one colour block per light."""
    pm = QPixmap(w, h)
    pm.fill(Qt.transparent)
    if not show.lights:
        return pm
    p = QPainter(pm)
    seg = w / len(show.lights)
    for i, light in enumerate(show.lights):
        c = light_color(show, scene, light)
        rect = QRectF(i * seg, 0, seg - 1, h)
        if c is None:
            p.fillRect(rect, QColor(90, 90, 90))
            p.setPen(QColor(150, 150, 150))
            p.drawText(rect, Qt.AlignCenter, "?")
        else:
            p.fillRect(rect, c)
            p.setPen(QColor(110, 110, 110))
            p.drawRect(rect.adjusted(0, 0, -0.5, -0.5))
    p.end()
    return pm


def scene_icon(show: Show, scene: Scene) -> QIcon:
    return QIcon(scene_strip_pixmap(show, scene, 48, 14))


class Swatch(QWidget):
    """A round 'lamp' showing a colour, with a caption below."""

    def __init__(self, caption: str = "", parent=None):
        super().__init__(parent)
        self.caption = caption
        self.color: QColor | None = QColor(0, 0, 0)
        self.setMinimumSize(64, 78)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def sizeHint(self):
        return QSize(72, 82)

    def set_color(self, c: QColor | None):
        self.color = c
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        d = min(self.width() - 8, 54)
        x = (self.width() - d) / 2
        rect = QRectF(x, 4, d, d)
        if self.color is None:
            p.setBrush(QBrush(QColor(70, 70, 70), Qt.BDiagPattern))
            p.setPen(QPen(QColor(140, 140, 140), 1))
            p.drawEllipse(rect)
            p.drawText(rect, Qt.AlignCenter, "?")
        else:
            # soft glow
            if self.color.value() > 0:
                glow = QColor(self.color)
                glow.setAlpha(70)
                p.setPen(Qt.NoPen)
                p.setBrush(glow)
                p.drawEllipse(rect.adjusted(-3, -3, 3, 3))
            p.setBrush(self.color)
            p.setPen(QPen(QColor(120, 120, 120), 1))
            p.drawEllipse(rect)
        p.setPen(self.palette().windowText().color())
        p.drawText(QRectF(0, d + 8, self.width(), 16),
                   Qt.AlignHCenter | Qt.AlignTop,
                   p.fontMetrics().elidedText(self.caption, Qt.ElideRight,
                                              self.width()))
        p.end()


class SwatchRow(QWidget):
    """One Swatch per light in the show."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.swatches: list[Swatch] = []

    def rebuild(self, show: Show):
        for s in self.swatches:
            s.deleteLater()
        self.swatches = []
        while self.lay.count():
            self.lay.takeAt(0)
        for light in show.lights:
            sw = Swatch(light.name)
            sw.setToolTip(f"{light.name} (DMX {light.address})\n"
                          "'?' = profile has no colour channels to preview")
            self.swatches.append(sw)
            self.lay.addWidget(sw)
        self.lay.addStretch(1)

    def show_scene(self, show: Show, scene: Scene | None):
        for sw, light in zip(self.swatches, show.lights):
            sw.set_color(light_color(show, scene, light) if scene
                         else QColor(0, 0, 0))
