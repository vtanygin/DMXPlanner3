"""Tab 3: Scenes - 30 banks x 8 scenes, channel values for every light."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QPushButton, QSpinBox,
    QLabel, QLineEdit, QPlainTextEdit, QTabWidget, QTableWidget,
    QTableWidgetItem, QSlider, QHeaderView, QTreeWidget, QTreeWidgetItem,
    QMessageBox, QSplitter, QGroupBox, QFormLayout, QAbstractItemView,
    QButtonGroup, QToolButton, QMenu,
)

from model import (Show, Scene, Light, NUM_BANKS, SCENES_PER_BANK,
                   location_text, percent)
from widgets import SwatchRow, scene_icon


class LightPage(QWidget):
    """Faders for one light inside the current scene."""
    valueChanged = Signal()

    COLS = ["Ch", "Name", "On controller", "DMX", "Fader", "Value", "%",
            "Meaning"]

    def __init__(self, show: Show, light: Light, parent=None):
        super().__init__(parent)
        self.show_data = show
        self.light = light
        self.profile = show.profile(light.profile_id)
        self.scene: Scene | None = None
        self.sliders: list[QSlider] = []
        self.spins: list[QSpinBox] = []
        self._loading = False

        n = len(self.profile.channels) if self.profile else 0
        head = QLabel(
            f"<b>{light.name}</b> — {self.profile.name if self.profile else 'no profile!'}"
            f" — DMX {light.address}-{light.address + n - 1} — "
            f"Ch 1 on {location_text(light.address)}")
        b_zero = QPushButton("All channels to 0")
        b_zero.clicked.connect(self._zero)
        b_same = QPushButton("Copy to other lights with this profile")
        b_same.setToolTip("Copy this light's values in this scene to every "
                          "other light that uses the same profile")
        b_same.clicked.connect(self._copy_same)
        hb = QHBoxLayout()
        hb.addWidget(head, 1)
        hb.addWidget(b_zero)
        hb.addWidget(b_same)

        self.table = QTableWidget(n, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        hh = self.table.horizontalHeader()
        for c, w in enumerate((34, 130, 170, 44, 220, 64, 44)):
            self.table.setColumnWidth(c, w)
        hh.setSectionResizeMode(7, QHeaderView.Stretch)

        for i in range(n):
            ch = self.profile.channels[i]
            addr = light.address + i
            cells = [str(i + 1), ch.name, location_text(addr), str(addr)]
            for c, text in enumerate(cells):
                it = QTableWidgetItem(text)
                it.setFlags(Qt.ItemIsEnabled)
                if c in (0, 3):
                    it.setTextAlignment(Qt.AlignCenter)
                if c == 1:
                    it.setToolTip(f"Role: {ch.role}")
                self.table.setItem(i, c, it)
            sl = QSlider(Qt.Horizontal)
            sl.setRange(0, 255)
            sp = QSpinBox()
            sp.setRange(0, 255)
            sl.valueChanged.connect(lambda v, idx=i: self._on_value(idx, v, "slider"))
            sp.valueChanged.connect(lambda v, idx=i: self._on_value(idx, v, "spin"))
            self.table.setCellWidget(i, 4, sl)
            self.table.setCellWidget(i, 5, sp)
            for c in (6, 7):
                it = QTableWidgetItem("")
                it.setFlags(Qt.ItemIsEnabled)
                self.table.setItem(i, c, it)
            self.sliders.append(sl)
            self.spins.append(sp)

        lay = QVBoxLayout(self)
        lay.addLayout(hb)
        lay.addWidget(self.table)

    def set_scene(self, scene: Scene):
        self.scene = scene
        self._loading = True
        for i, (sl, sp) in enumerate(zip(self.sliders, self.spins)):
            v = scene.get(self.light.id, i + 1)
            sl.setValue(v)
            sp.setValue(v)
        self._loading = False
        self._update_text()

    def _update_text(self):
        if not self.profile or not self.scene:
            return
        vals = self.scene.light_values(self.light.id)
        for i in range(len(self.sliders)):
            v = vals.get(i + 1, 0)
            self.table.item(i, 6).setText(f"{percent(v)}%")
            meaning = self.profile.describe(i + 1, v, vals)
            it = self.table.item(i, 7)
            it.setText(meaning)
            it.setToolTip(meaning)
            dim = "(no effect" in meaning
            it.setForeground(QColor(140, 140, 140) if dim
                             else self.palette().text().color())

    def _on_value(self, idx: int, v: int, src: str):
        if self._loading or not self.scene:
            return
        self._loading = True
        if src == "slider":
            self.spins[idx].setValue(v)
        else:
            self.sliders[idx].setValue(v)
        self._loading = False
        self.scene.set(self.light.id, idx + 1, v)
        self._update_text()
        self.valueChanged.emit()

    def _zero(self):
        if self.scene:
            self.scene.values.pop(self.light.id, None)
            self.set_scene(self.scene)
            self.valueChanged.emit()

    def _copy_same(self):
        if not self.scene:
            return
        others = [l for l in self.show_data.lights
                  if l.profile_id == self.light.profile_id
                  and l.id != self.light.id]
        if not others:
            QMessageBox.information(self, "Copy", "No other lights use this profile.")
            return
        vals = self.scene.light_values(self.light.id)
        for l in others:
            if vals:
                self.scene.values[l.id] = dict(vals)
            else:
                self.scene.values.pop(l.id, None)
        self.valueChanged.emit()
        # let the parent refresh the other pages
        self.window().statusBar().showMessage(
            f"Copied to: {', '.join(l.name for l in others)}", 4000)


class ScenesTab(QWidget):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.show_data: Show | None = None
        self.bank = 1
        self.scene_no = 1
        self.clipboard: Scene | None = None
        self._loading = False
        self.pages: list[LightPage] = []

        # ---------------- left: bank + scene buttons ----------------
        self.bank_spin = QSpinBox()
        self.bank_spin.setRange(1, NUM_BANKS)
        self.bank_spin.setPrefix("Bank ")
        self.bank_spin.valueChanged.connect(self._on_bank)
        b_prev = QToolButton()
        b_prev.setText("◀")
        b_next = QToolButton()
        b_next.setText("▶")
        b_prev.clicked.connect(lambda: self.bank_spin.setValue(self.bank_spin.value() - 1))
        b_next.clicked.connect(lambda: self.bank_spin.setValue(self.bank_spin.value() + 1))
        bank_row = QHBoxLayout()
        bank_row.addWidget(b_prev)
        bank_row.addWidget(self.bank_spin, 1)
        bank_row.addWidget(b_next)

        self.scene_buttons: list[QPushButton] = []
        self.btn_group = QButtonGroup(self)
        self.btn_group.setExclusive(True)
        grid = QGridLayout()
        for i in range(SCENES_PER_BANK):
            b = QPushButton()
            b.setCheckable(True)
            b.setMinimumHeight(46)
            b.setIconSize(QSize(48, 14))
            b.clicked.connect(lambda _c=False, n=i + 1: self.select(self.bank, n))
            self.btn_group.addButton(b)
            self.scene_buttons.append(b)
            grid.addWidget(b, i // 2, i % 2)

        self.overview = QTreeWidget()
        self.overview.setHeaderLabels(["Programmed scenes", ""])
        self.overview.setColumnCount(2)
        self.overview.setIconSize(QSize(48, 14))
        self.overview.itemClicked.connect(self._on_overview)

        left = QVBoxLayout()
        left.addLayout(bank_row)
        left.addLayout(grid)
        left.addWidget(self.overview, 1)
        left_w = QWidget()
        left_w.setLayout(left)

        # ---------------- right: scene editor ----------------
        self.title_lbl = QLabel()
        f = self.title_lbl.font()
        f.setPointSize(f.pointSize() + 3)
        f.setBold(True)
        self.title_lbl.setFont(f)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("e.g. Drop – full red")
        self.notes_edit = QPlainTextEdit()
        self.notes_edit.setMaximumHeight(46)
        self.name_edit.textEdited.connect(self._on_meta)
        self.notes_edit.textChanged.connect(self._on_meta)

        b_copy = QPushButton("Copy scene")
        b_paste = QPushButton("Paste scene")
        b_clear = QPushButton("Clear scene")
        b_swap = QPushButton("Move/Swap to…")
        b_copy.clicked.connect(self._copy)
        b_paste.clicked.connect(self._paste)
        b_clear.clicked.connect(self._clear)
        self.swap_menu = QMenu(self)
        b_swap.setMenu(self.swap_menu)
        self.swap_menu.aboutToShow.connect(self._build_swap_menu)
        tools = QHBoxLayout()
        for b in (b_copy, b_paste, b_clear, b_swap):
            tools.addWidget(b)
        tools.addStretch(1)

        form = QFormLayout()
        form.addRow("Name:", self.name_edit)
        form.addRow("Notes:", self.notes_edit)

        self.swatches = SwatchRow()
        prev_box = QGroupBox("Rough color preview (uses channels tagged "
                             "Red/Green/Blue/White/Amber/UV/Dimmer)")
        pl = QVBoxLayout(prev_box)
        pl.addWidget(self.swatches)

        self.light_tabs = QTabWidget()
        self.no_lights_lbl = QLabel("Add lights in the Patch tab first.")
        self.no_lights_lbl.setAlignment(Qt.AlignCenter)

        right = QVBoxLayout()
        right.addWidget(self.title_lbl)
        right.addLayout(form)
        right.addLayout(tools)
        right.addWidget(prev_box)
        right.addWidget(self.light_tabs, 1)
        right.addWidget(self.no_lights_lbl, 1)
        right_w = QWidget()
        right_w.setLayout(right)

        split = QSplitter()
        split.addWidget(left_w)
        split.addWidget(right_w)
        split.setStretchFactor(1, 1)
        split.setSizes([330, 900])
        lay = QHBoxLayout(self)
        lay.addWidget(split)

    # ------------------------------------------------------------------
    def set_show(self, show: Show):
        self.show_data = show
        self.bank, self.scene_no = 1, 1
        self.refresh()

    def current(self) -> Scene:
        return self.show_data.scene(self.bank, self.scene_no)

    def refresh(self):
        """Rebuild light pages (patch/profiles may have changed)."""
        s = self.show_data
        tab_idx = self.light_tabs.currentIndex()
        self.light_tabs.clear()
        for p in self.pages:
            p.deleteLater()
        self.pages = []
        for l in s.lights:
            page = LightPage(s, l)
            page.valueChanged.connect(self._on_values)
            self.pages.append(page)
            self.light_tabs.addTab(page, f"{l.name}  (DMX {l.address})")
        if self.pages:
            self.light_tabs.setCurrentIndex(max(0, min(tab_idx, len(self.pages) - 1)))
        self.light_tabs.setVisible(bool(self.pages))
        self.no_lights_lbl.setVisible(not self.pages)
        self.swatches.rebuild(s)
        self.select(self.bank, self.scene_no)
        self._fill_overview()

    def select(self, bank: int, scene_no: int):
        self.bank, self.scene_no = bank, scene_no
        self._loading = True
        self.bank_spin.setValue(bank)
        sc = self.current()
        self.title_lbl.setText(f"Bank {bank} · Scene {scene_no}")
        self.name_edit.setText(sc.name)
        self.notes_edit.setPlainText(sc.notes)
        self._loading = False
        for p in self.pages:
            p.set_scene(sc)
        self._update_buttons()
        self.swatches.show_scene(self.show_data, sc)

    def _update_buttons(self):
        for i, b in enumerate(self.scene_buttons):
            sc = self.show_data.scene(self.bank, i + 1)
            label = f"Scene {i+1}"
            if sc.name:
                name = sc.name if len(sc.name) <= 18 else sc.name[:17] + "…"
                label += f"\n{name}"
            elif sc.is_used():
                label += "\n(unnamed)"
            b.setText(label)
            b.setIcon(scene_icon(self.show_data, sc) if sc.is_used() else QIcon())
            b.setToolTip(sc.notes or sc.name)
            b.setChecked(i + 1 == self.scene_no)
            f = b.font()
            f.setBold(sc.is_used())
            b.setFont(f)

    def _fill_overview(self):
        self.overview.clear()
        for b in range(1, NUM_BANKS + 1):
            used = [(n, self.show_data.scene(b, n))
                    for n in range(1, SCENES_PER_BANK + 1)
                    if self.show_data.scene(b, n).is_used()]
            if not used:
                continue
            top = QTreeWidgetItem([f"Bank {b}", f"{len(used)}/8"])
            top.setData(0, Qt.UserRole, (b, 1))
            for n, sc in used:
                it = QTreeWidgetItem([f"S{n}  {sc.name or '(unnamed)'}", ""])
                it.setIcon(1, scene_icon(self.show_data, sc))
                it.setData(0, Qt.UserRole, (b, n))
                top.addChild(it)
            self.overview.addTopLevelItem(top)
            top.setExpanded(True)
        self.overview.resizeColumnToContents(0)

    # ------------------------------------------------------------ events
    def _on_bank(self, v: int):
        if not self._loading:
            self.select(v, self.scene_no)

    def _on_overview(self, item: QTreeWidgetItem, _col: int):
        data = item.data(0, Qt.UserRole)
        if data:
            self.select(*data)

    def _on_meta(self):
        if self._loading:
            return
        sc = self.current()
        sc.name = self.name_edit.text()
        sc.notes = self.notes_edit.toPlainText()
        self._update_buttons()
        self._fill_overview()
        self.changed.emit()

    def _on_values(self):
        sc = self.current()
        # values may have been copied to other lights -> refresh all pages
        for p in self.pages:
            if p is not self.sender():
                p.set_scene(sc)
        self.swatches.show_scene(self.show_data, sc)
        self._update_buttons()
        self._fill_overview()
        self.changed.emit()

    def _copy(self):
        self.clipboard = self.current().copy()
        self.window().statusBar().showMessage(
            f"Copied Bank {self.bank} · Scene {self.scene_no}", 3000)

    def _paste(self):
        if not self.clipboard:
            return
        if self.current().is_used() and QMessageBox.question(
                self, "Paste", "Overwrite this scene?") != QMessageBox.Yes:
            return
        self.show_data.banks[self.bank - 1][self.scene_no - 1] = self.clipboard.copy()
        self._after_structure_change()

    def _clear(self):
        if QMessageBox.question(self, "Clear", "Clear this scene (all values, "
                                "name and notes)?") != QMessageBox.Yes:
            return
        self.show_data.banks[self.bank - 1][self.scene_no - 1] = Scene()
        self._after_structure_change()

    def _build_swap_menu(self):
        self.swap_menu.clear()
        for b in range(1, NUM_BANKS + 1):
            sub = self.swap_menu.addMenu(f"Bank {b}")
            for n in range(1, SCENES_PER_BANK + 1):
                sc = self.show_data.scene(b, n)
                act = sub.addAction(f"Scene {n}  {sc.name or ('(used)' if sc.is_used() else '')}")
                act.triggered.connect(lambda _=False, bb=b, nn=n: self._swap(bb, nn))

    def _swap(self, b: int, n: int):
        banks = self.show_data.banks
        a = banks[self.bank - 1][self.scene_no - 1]
        banks[self.bank - 1][self.scene_no - 1] = banks[b - 1][n - 1]
        banks[b - 1][n - 1] = a
        self.window().statusBar().showMessage(
            "Swapped scenes. Note: chases still point to the old Bank/Scene "
            "numbers.", 6000)
        self.bank, self.scene_no = b, n
        self._after_structure_change()

    def _after_structure_change(self):
        self.select(self.bank, self.scene_no)
        self._fill_overview()
        self.changed.emit()

