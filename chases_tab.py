"""Tab 4: Chases - ordered lists of Bank/Scene steps, with a live preview."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal, QTimer, QSize
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem,
    QPushButton, QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QLabel,
    QFormLayout, QGroupBox, QSplitter, QAbstractItemView, QComboBox,
)

from model import Show, Chase, ChaseStep, NUM_BANKS, SCENES_PER_BANK
from widgets import SwatchRow, scene_icon


class ChasesTab(QWidget):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.show_data: Show | None = None
        self._loading = False
        self.play_index = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

        # ---------- left: the 6 chases ----------
        self.chase_list = QListWidget()
        self.chase_list.currentRowChanged.connect(lambda _r: self._load_chase())
        left = QVBoxLayout()
        left.addWidget(QLabel("<b>Chases</b>"))
        left.addWidget(self.chase_list)
        left_w = QWidget()
        left_w.setLayout(left)

        # ---------- right ----------
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("e.g. Build-up strobe")
        self.notes_edit = QPlainTextEdit()
        self.notes_edit.setMaximumHeight(46)
        self.time_spin = QDoubleSpinBox()
        self.time_spin.setRange(0.05, 600)
        self.time_spin.setDecimals(2)
        self.time_spin.setSingleStep(0.1)
        self.time_spin.setSuffix(" s per step")
        self.time_spin.setToolTip("Planned step time - used for the preview "
                                  "below and printed on the cheat sheet. Set "
                                  "the real speed with the controller's Speed fader.")
        self.total_lbl = QLabel()
        self.name_edit.textEdited.connect(self._on_meta)
        self.notes_edit.textChanged.connect(self._on_meta)
        self.time_spin.valueChanged.connect(self._on_meta)
        tr = QHBoxLayout()
        tr.addWidget(self.time_spin)
        tr.addWidget(self.total_lbl, 1)
        form = QFormLayout()
        form.addRow("Name:", self.name_edit)
        form.addRow("Notes:", self.notes_edit)
        form.addRow("Step time:", tr)

        # steps list
        self.steps = QListWidget()
        self.steps.setIconSize(QSize(48, 14))
        self.steps.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.steps.setDragDropMode(QAbstractItemView.InternalMove)
        self.steps.model().rowsMoved.connect(self._on_rows_moved)
        self.steps.currentRowChanged.connect(self._preview_selected)
        self.steps.itemDoubleClicked.connect(self._jump_to_scene)

        b_up = QPushButton("▲")
        b_dn = QPushButton("▼")
        b_dup = QPushButton("Duplicate")
        b_rem = QPushButton("Remove")
        b_clr = QPushButton("Clear all")
        b_up.clicked.connect(lambda: self._move(-1))
        b_dn.clicked.connect(lambda: self._move(1))
        b_dup.clicked.connect(self._dup)
        b_rem.clicked.connect(self._remove)
        b_clr.clicked.connect(self._clear)
        sb = QHBoxLayout()
        for b in (b_up, b_dn, b_dup, b_rem, b_clr):
            sb.addWidget(b)
        sb.addStretch(1)

        # add step
        self.add_bank = QSpinBox()
        self.add_bank.setRange(1, NUM_BANKS)
        self.add_bank.setPrefix("Bank ")
        self.add_scene = QComboBox()
        self.add_scene.setIconSize(QSize(48, 14))
        self.add_scene.setMinimumWidth(230)
        self.add_bank.valueChanged.connect(self._fill_add_scene)
        b_add = QPushButton("+ Add step")
        b_add_bank = QPushButton("+ Add every used scene in bank")
        b_add.clicked.connect(self._add_step)
        b_add_bank.clicked.connect(self._add_bank)
        ab = QHBoxLayout()
        ab.addWidget(self.add_bank)
        ab.addWidget(self.add_scene)
        ab.addWidget(b_add)
        ab.addWidget(b_add_bank)
        ab.addStretch(1)

        steps_box = QGroupBox("Steps  (drag to reorder · double-click to "
                              "open the scene)")
        sl = QVBoxLayout(steps_box)
        sl.addWidget(self.steps)
        sl.addLayout(sb)
        sl.addLayout(ab)

        # preview
        self.swatches = SwatchRow()
        self.play_btn = QPushButton("▶ Play preview")
        self.play_btn.setCheckable(True)
        self.play_btn.toggled.connect(self._play)
        self.step_lbl = QLabel()
        pv = QGroupBox("Preview")
        pl = QVBoxLayout(pv)
        ph = QHBoxLayout()
        ph.addWidget(self.play_btn)
        ph.addWidget(self.step_lbl, 1)
        pl.addLayout(ph)
        pl.addWidget(self.swatches)

        right = QVBoxLayout()
        right.addLayout(form)
        right.addWidget(steps_box, 1)
        right.addWidget(pv)
        self.right_w = QWidget()
        self.right_w.setLayout(right)

        split = QSplitter()
        split.addWidget(left_w)
        split.addWidget(self.right_w)
        split.setStretchFactor(1, 1)
        split.setSizes([240, 900])
        lay = QHBoxLayout(self)
        lay.addWidget(split)

        # set by main window so a double-click can open the scene
        self.open_scene_callback = None

    # ------------------------------------------------------------------
    def set_show(self, show: Show):
        self.show_data = show
        self.refresh()
        self.chase_list.setCurrentRow(0)

    def refresh(self):
        row = max(0, self.chase_list.currentRow())
        self._loading = True
        self.chase_list.clear()
        for i, c in enumerate(self.show_data.chases):
            self.chase_list.addItem(self._chase_label(i, c))
        self.chase_list.setCurrentRow(row)
        self._loading = False
        self.swatches.rebuild(self.show_data)
        self._fill_add_scene()
        self._load_chase()

    @staticmethod
    def _chase_label(i: int, c: Chase) -> str:
        t = f"Chase {i+1}"
        if c.name:
            t += f": {c.name}"
        if c.steps:
            t += f"  ({len(c.steps)} steps)"
        return t

    def chase(self) -> Chase | None:
        r = self.chase_list.currentRow()
        if self.show_data and 0 <= r < len(self.show_data.chases):
            return self.show_data.chases[r]
        return None

    def _emit(self):
        if not self._loading:
            r = self.chase_list.currentRow()
            if r >= 0:
                self.chase_list.item(r).setText(self._chase_label(r, self.chase()))
            self.changed.emit()

    def _load_chase(self):
        if self._loading:
            return
        self.play_btn.setChecked(False)
        c = self.chase()
        self.right_w.setEnabled(c is not None)
        if not c:
            return
        self._loading = True
        self.name_edit.setText(c.name)
        self.notes_edit.setPlainText(c.notes)
        self.time_spin.setValue(c.step_time)
        self._loading = False
        self._fill_steps()

    def _fill_steps(self, select: int | None = None):
        c = self.chase()
        self._loading = True
        self.steps.clear()
        for i, st in enumerate(c.steps):
            sc = self.show_data.scene(st.bank, st.scene)
            text = f"{i+1:>3}.  Bank {st.bank} · Scene {st.scene}   {sc.name}"
            if not sc.is_used():
                text += "   ⚠ empty scene"
            it = QListWidgetItem(scene_icon(self.show_data, sc), text)
            it.setData(Qt.UserRole, i)
            self.steps.addItem(it)
        self._loading = False
        if select is not None and 0 <= select < self.steps.count():
            self.steps.setCurrentRow(select)
        self._update_total()

    def _update_total(self):
        c = self.chase()
        if c:
            total = c.step_time * len(c.steps)
            self.total_lbl.setText(f"  →  {len(c.steps)} steps, "
                                   f"full cycle ≈ {total:.2f} s")

    def _fill_add_scene(self):
        b = self.add_bank.value()
        cur = self.add_scene.currentIndex()
        self.add_scene.clear()
        for n in range(1, SCENES_PER_BANK + 1):
            sc = self.show_data.scene(b, n)
            label = f"Scene {n}  {sc.name or ('(unnamed)' if sc.is_used() else '(empty)')}"
            self.add_scene.addItem(scene_icon(self.show_data, sc), label, n)
        self.add_scene.setCurrentIndex(max(0, cur))

    # ------------------------------------------------------------ edits
    def _on_meta(self):
        c = self.chase()
        if self._loading or not c:
            return
        c.name = self.name_edit.text()
        c.notes = self.notes_edit.toPlainText()
        c.step_time = self.time_spin.value()
        if self.timer.isActive():
            self.timer.setInterval(int(c.step_time * 1000))
        self._update_total()
        self._emit()

    def _selected_rows(self) -> list[int]:
        return sorted(self.steps.row(i) for i in self.steps.selectedItems())

    def _add_step(self):
        c = self.chase()
        if not c:
            return
        c.steps.append(ChaseStep(self.add_bank.value(), self.add_scene.currentData()))
        self._fill_steps(len(c.steps) - 1)
        self._emit()

    def _add_bank(self):
        c = self.chase()
        b = self.add_bank.value()
        for n in range(1, SCENES_PER_BANK + 1):
            if self.show_data.scene(b, n).is_used():
                c.steps.append(ChaseStep(b, n))
        self._fill_steps(len(c.steps) - 1)
        self._emit()

    def _move(self, d: int):
        c = self.chase()
        r = self.steps.currentRow()
        if c and 0 <= r < len(c.steps) and 0 <= r + d < len(c.steps):
            c.steps[r], c.steps[r + d] = c.steps[r + d], c.steps[r]
            self._fill_steps(r + d)
            self._emit()

    def _dup(self):
        c = self.chase()
        rows = self._selected_rows()
        if not rows:
            return
        copies = [ChaseStep(c.steps[r].bank, c.steps[r].scene) for r in rows]
        at = rows[-1] + 1
        c.steps[at:at] = copies
        self._fill_steps(at)
        self._emit()

    def _remove(self):
        c = self.chase()
        rows = self._selected_rows()
        for r in reversed(rows):
            del c.steps[r]
        self._fill_steps(min(rows[0], len(c.steps) - 1) if rows else None)
        self._emit()

    def _clear(self):
        c = self.chase()
        c.steps.clear()
        self._fill_steps()
        self._emit()

    def _on_rows_moved(self, *_):
        """Drag & drop reorder: rebuild step order from item data."""
        if self._loading:
            return
        c = self.chase()
        order = [self.steps.item(i).data(Qt.UserRole) for i in range(self.steps.count())]
        c.steps = [c.steps[i] for i in order]
        QTimer.singleShot(0, lambda: self._fill_steps(self.steps.currentRow()))
        self._emit()

    def _jump_to_scene(self, item: QListWidgetItem):
        c = self.chase()
        st = c.steps[self.steps.row(item)]
        if self.open_scene_callback:
            self.open_scene_callback(st.bank, st.scene)

    # ------------------------------------------------------------ preview
    def _show_step(self, i: int):
        c = self.chase()
        if not c or not c.steps:
            self.swatches.show_scene(self.show_data, None)
            self.step_lbl.setText("")
            return
        st = c.steps[i % len(c.steps)]
        sc = self.show_data.scene(st.bank, st.scene)
        self.swatches.show_scene(self.show_data, sc)
        self.step_lbl.setText(f"Step {i % len(c.steps) + 1}/{len(c.steps)}: "
                              f"Bank {st.bank} · Scene {st.scene}  {sc.name}")

    def _preview_selected(self, row: int):
        if not self.timer.isActive() and row >= 0:
            self._show_step(row)

    def _play(self, on: bool):
        c = self.chase()
        if on and c and c.steps:
            self.play_btn.setText("■ Stop")
            self.play_index = 0
            self._show_step(0)
            self.timer.start(int(c.step_time * 1000))
        else:
            self.timer.stop()
            self.play_btn.setText("▶ Play preview")
            if on:
                self.play_btn.setChecked(False)

    def _tick(self):
        self.play_index += 1
        self._show_step(self.play_index)
