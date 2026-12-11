"""Tab 2: Patch - which lights are in the rig and at which DMX address."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal, QRectF, QSize
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QPushButton, QComboBox, QSpinBox, QHeaderView, QLabel, QMessageBox,
    QAbstractItemView, QLineEdit, QFormLayout, QPlainTextEdit, QGroupBox,
)

from model import (Show, Light, NUM_FIXTURES, CHANNELS_PER_FIXTURE,
                   MAX_ADDRESS, fixture_button_range, location_text)


def light_hue_color(i: int) -> QColor:
    return QColor.fromHsv((i * 67) % 360, 140, 220)


class FixtureMap(QWidget):
    """12 rows (Fix buttons) x 16 cells (DMX channels) showing which light
    occupies each DMX address. Red = overlap."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.show_data: Show | None = None
        self.setMinimumHeight(NUM_FIXTURES * 20 + 26)

    def sizeHint(self):
        return QSize(700, NUM_FIXTURES * 22 + 26)

    def paintEvent(self, _):
        if not self.show_data:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        label_w = 56
        name_w = 170
        cols = CHANNELS_PER_FIXTURE
        cw = max(18, (self.width() - label_w - name_w - 8) / cols)
        rh = (self.height() - 22) / NUM_FIXTURES
        fg = self.palette().windowText().color()

        # who occupies what
        occ: dict[int, list[int]] = {}
        for idx, l in enumerate(self.show_data.lights):
            for a in range(l.address,
                           l.address + self.show_data.channel_count(l)):
                occ.setdefault(a, []).append(idx)

        p.setPen(fg)
        for c in range(cols):
            page = "A" if c < 8 else "B"
            p.drawText(QRectF(label_w + c * cw, 0, cw, 20), Qt.AlignCenter,
                       f"{page}{c % 8 + 1}")
        for f in range(NUM_FIXTURES):
            y = 22 + f * rh
            p.setPen(fg)
            p.drawText(QRectF(0, y, label_w - 4, rh),
                       Qt.AlignRight | Qt.AlignVCenter, f"Fix {f+1}")
            names = []
            for c in range(cols):
                addr = f * cols + c + 1
                rect = QRectF(label_w + c * cw + 1, y + 1, cw - 2, rh - 2)
                who = occ.get(addr, [])
                if not who:
                    p.setPen(QPen(QColor(128, 128, 128, 90)))
                    p.setBrush(Qt.NoBrush)
                elif len(who) > 1:
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(220, 40, 40))
                else:
                    p.setPen(Qt.NoPen)
                    p.setBrush(light_hue_color(who[0]))
                p.drawRoundedRect(rect, 3, 3)
                if who:
                    l = self.show_data.lights[who[0]]
                    ch = addr - l.address + 1
                    p.setPen(QColor(20, 20, 20))
                    p.drawText(rect, Qt.AlignCenter, str(ch))
                for w in who:
                    n = self.show_data.lights[w].name
                    if n not in names:
                        names.append(n)
            p.setPen(fg)
            p.drawText(QRectF(label_w + cols * cw + 8, y, name_w, rh),
                       Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(", ".join(names),
                                                  Qt.ElideRight, name_w))
        p.end()


class PatchTab(QWidget):
    changed = Signal()

    COLS = ["Light name", "Profile", "Start address", "Channels",
            "DMX range", "Ch 1 is on…", "Warnings"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.show_data: Show | None = None
        self._loading = False

        # Show info
        self.title_edit = QLineEdit()
        self.notes_edit = QPlainTextEdit()
        self.notes_edit.setMaximumHeight(50)
        self.title_edit.textEdited.connect(self._on_show_meta)
        self.notes_edit.textChanged.connect(self._on_show_meta)
        info = QGroupBox("Show")
        f = QFormLayout(info)
        f.addRow("Title:", self.title_edit)
        f.addRow("Notes:", self.notes_edit)

        help_lbl = QLabel(
            f"Each Fixture button controls 16 DMX addresses (Fix 1 = 1-16, "
            f"Fix 2 = 17-32 … Fix 12 = 177-192). Faders 1-8 are Page A, "
            f"9-16 are Page B. Set each light's address on the light itself "
            f"to the <b>Start address</b> shown here.")
        help_lbl.setWordWrap(True)

        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Interactive)
        hh.setSectionResizeMode(6, QHeaderView.Stretch)
        for c, w in enumerate((150, 200, 100, 70, 90, 190)):
            self.table.setColumnWidth(c, w)
        self.table.itemChanged.connect(self._on_item)

        b_add = QPushButton("+ Add light")
        b_rem = QPushButton("− Remove light")
        b_up = QPushButton("▲ Up")
        b_dn = QPushButton("▼ Down")
        b_auto = QPushButton("Auto-address (one light per Fix button)")
        b_add.clicked.connect(self._add)
        b_rem.clicked.connect(self._remove)
        b_up.clicked.connect(lambda: self._move(-1))
        b_dn.clicked.connect(lambda: self._move(1))
        b_auto.clicked.connect(self._auto)
        br = QHBoxLayout()
        for b in (b_add, b_rem, b_up, b_dn):
            br.addWidget(b)
        br.addStretch(1)
        br.addWidget(b_auto)

        self.map = FixtureMap()
        map_box = QGroupBox("Controller map  (numbers = light channel; "
                            "red = two lights on the same address)")
        ml = QVBoxLayout(map_box)
        ml.addWidget(self.map)

        lay = QVBoxLayout(self)
        lay.addWidget(info)
        lay.addWidget(help_lbl)
        lay.addWidget(self.table, 2)
        lay.addLayout(br)
        lay.addWidget(map_box, 3)

    def set_show(self, show: Show):
        self.show_data = show
        self.map.show_data = show
        self._loading = True
        self.title_edit.setText(show.title)
        self.notes_edit.setPlainText(show.notes)
        self._loading = False
        self.refresh()

    def _emit(self):
        if not self._loading:
            self.changed.emit()

    def _on_show_meta(self):
        if self._loading:
            return
        self.show_data.title = self.title_edit.text()
        self.show_data.notes = self.notes_edit.toPlainText()
        self._emit()

    # ----------------------------------------------------------------
    def refresh(self):
        s = self.show_data
        row = self.table.currentRow()
        self._loading = True
        self.table.setRowCount(len(s.lights))
        for i, l in enumerate(s.lights):
            name = QTableWidgetItem(l.name)
            name.setBackground(light_hue_color(i).lighter(115))
            name.setForeground(QColor(20, 20, 20))
            self.table.setItem(i, 0, name)

            combo = QComboBox()
            combo.addItem("— choose profile —", "")
            for p in s.profiles:
                combo.addItem(f"{p.name} ({len(p.channels)} ch)", p.id)
            idx = combo.findData(l.profile_id)
            combo.setCurrentIndex(max(0, idx))
            combo.currentIndexChanged.connect(
                lambda _i, c=combo, lid=l.id: self._on_profile(lid, c.currentData()))
            self.table.setCellWidget(i, 1, combo)

            spin = QSpinBox()
            spin.setRange(1, 512)
            spin.setValue(l.address)
            spin.setKeyboardTracking(False)
            spin.valueChanged.connect(
                lambda v, lid=l.id: self._on_address(lid, v))
            self.table.setCellWidget(i, 2, spin)
            self._fill_info(i)
        self._loading = False
        if s.lights:
            self.table.selectRow(max(0, min(row, len(s.lights) - 1)))
        self.map.update()

    def _fill_info(self, i: int):
        s = self.show_data
        l = s.lights[i]
        n = s.channel_count(l)
        issues = s.patch_issues().get(l.id, [])
        vals = [str(n), f"{l.address}-{l.address + n - 1}" if n else "",
                location_text(l.address), "; ".join(issues) or "OK"]
        was = self._loading
        self._loading = True
        for c, v in enumerate(vals, start=3):
            it = QTableWidgetItem(v)
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            if c == 6:
                it.setForeground(QColor(200, 40, 40) if issues
                                 else QColor(40, 150, 60))
                it.setToolTip("\n".join(issues))
            self.table.setItem(i, c, it)
        self._loading = was

    def _refresh_info(self):
        for i in range(len(self.show_data.lights)):
            self._fill_info(i)
        self.map.update()

    def _on_item(self, item: QTableWidgetItem):
        if self._loading or item.column() != 0:
            return
        self.show_data.lights[item.row()].name = item.text()
        self.map.update()
        self._emit()

    def _on_profile(self, light_id: str, profile_id: str):
        if self._loading:
            return
        self.show_data.light(light_id).profile_id = profile_id or ""
        self._refresh_info()
        self._emit()

    def _on_address(self, light_id: str, value: int):
        if self._loading:
            return
        self.show_data.light(light_id).address = value
        self._refresh_info()
        self._emit()

    def _add(self):
        s = self.show_data
        if len(s.lights) >= NUM_FIXTURES:
            if QMessageBox.question(
                    self, "Add light",
                    f"The controller supports {NUM_FIXTURES} fixtures. "
                    "Add another anyway?") != QMessageBox.Yes:
                return
        prof = s.lights[-1].profile_id if s.lights else (
            s.profiles[0].id if s.profiles else "")
        s.lights.append(Light(f"Light {len(s.lights)+1}", prof,
                              s.next_free_address()))
        self.refresh()
        self.table.selectRow(len(s.lights) - 1)
        self._emit()

    def _remove(self):
        r = self.table.currentRow()
        s = self.show_data
        if not (0 <= r < len(s.lights)):
            return
        l = s.lights[r]
        if QMessageBox.question(
                self, "Remove light",
                f"Remove '{l.name}'? Its values in all scenes will be "
                "deleted too.") != QMessageBox.Yes:
            return
        s.remove_light(l.id)
        self.refresh()
        self._emit()

    def _move(self, d: int):
        r = self.table.currentRow()
        s = self.show_data
        if 0 <= r < len(s.lights) and 0 <= r + d < len(s.lights):
            s.lights[r], s.lights[r + d] = s.lights[r + d], s.lights[r]
            self.refresh()
            self.table.selectRow(r + d)
            self._emit()

    def _auto(self):
        s = self.show_data
        if QMessageBox.question(
                self, "Auto-address",
                "Give light 1 address 1 (Fix 1), light 2 address 17 (Fix 2), "
                "and so on?\nLights with more than 16 channels take extra "
                "Fix buttons.") != QMessageBox.Yes:
            return
        fix = 1
        for l in s.lights:
            l.address = fixture_button_range(fix)[0]
            n = max(1, s.channel_count(l))
            fix += (n + CHANNELS_PER_FIXTURE - 1) // CHANNELS_PER_FIXTURE
        self.refresh()
        self._emit()
