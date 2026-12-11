"""Tab 1: Light channel profiles (what each channel of a light model does)."""
from __future__ import annotations

import json

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QListWidget, QPushButton, QLineEdit,
    QPlainTextEdit, QSpinBox, QTableWidget, QTableWidgetItem, QComboBox,
    QFormLayout, QGroupBox, QHeaderView, QMessageBox, QFileDialog, QLabel,
    QSplitter, QAbstractItemView,
)

from model import (Show, Profile, Channel, ValueRange, Condition, ROLES,
                   clamp, new_id)


def _int(text: str, default: int = 0) -> int:
    try:
        return int(text.strip())
    except ValueError:
        return default


class ProfilesTab(QWidget):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.show_data: Show | None = None
        self._loading = False

        # ---------- left: profile list ----------
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._on_select_profile)
        b_new = QPushButton("New")
        b_dup = QPushButton("Duplicate")
        b_del = QPushButton("Delete")
        b_imp = QPushButton("Import…")
        b_exp = QPushButton("Export…")
        b_new.clicked.connect(self._new_profile)
        b_dup.clicked.connect(self._dup_profile)
        b_del.clicked.connect(self._del_profile)
        b_imp.clicked.connect(self._import_profile)
        b_exp.clicked.connect(self._export_profile)
        b_imp.setToolTip("Import profiles from a .dmxprofile file or another show")
        b_exp.setToolTip("Save this profile to a file to reuse in other shows")
        left = QVBoxLayout()
        left.addWidget(QLabel("<b>Light profiles</b>"))
        left.addWidget(self.list)
        row1 = QHBoxLayout()
        for b in (b_new, b_dup, b_del):
            row1.addWidget(b)
        row2 = QHBoxLayout()
        for b in (b_imp, b_exp):
            row2.addWidget(b)
        left.addLayout(row1)
        left.addLayout(row2)
        left_w = QWidget()
        left_w.setLayout(left)

        # ---------- right: profile editor ----------
        self.name_edit = QLineEdit()
        self.model_edit = QLineEdit()
        self.notes_edit = QPlainTextEdit()
        self.notes_edit.setMaximumHeight(60)
        self.count_spin = QSpinBox()
        self.count_spin.setRange(1, 64)
        self.count_spin.setKeyboardTracking(False)
        self.name_edit.textEdited.connect(self._on_meta)
        self.model_edit.textEdited.connect(self._on_meta)
        self.notes_edit.textChanged.connect(self._on_meta)
        self.count_spin.valueChanged.connect(self._on_count)

        form = QFormLayout()
        form.addRow("Name:", self.name_edit)
        form.addRow("Make / model:", self.model_edit)
        form.addRow("Number of channels:", self.count_spin)
        form.addRow("Notes:", self.notes_edit)

        self.ch_table = QTableWidget(0, 5)
        self.ch_table.setHorizontalHeaderLabels(
            ["Ch", "Name", "Role", "Value ranges", "Conditional meaning"])
        hh = self.ch_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Interactive)
        hh.setSectionResizeMode(2, QHeaderView.Interactive)
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        hh.setSectionResizeMode(4, QHeaderView.Stretch)
        self.ch_table.setColumnWidth(1, 160)
        self.ch_table.setColumnWidth(2, 130)
        self.ch_table.verticalHeader().setVisible(False)
        self.ch_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.ch_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.ch_table.itemChanged.connect(self._on_ch_item)
        self.ch_table.currentCellChanged.connect(
            lambda *_: self._load_channel_details())

        # channel details
        self.detail_box = QGroupBox("Selected channel")
        self.range_table = QTableWidget(0, 3)
        self.range_table.setHorizontalHeaderLabels(["From", "To", "Meaning"])
        self.range_table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.Stretch)
        self.range_table.verticalHeader().setVisible(False)
        self.range_table.itemChanged.connect(self._on_range_item)
        self.cond_table = QTableWidget(0, 4)
        self.cond_table.setHorizontalHeaderLabels(
            ["When Ch", "is from", "to", "this channel means…"])
        self.cond_table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.Stretch)
        self.cond_table.verticalHeader().setVisible(False)
        self.cond_table.itemChanged.connect(self._on_cond_item)
        for t in (self.range_table, self.cond_table):
            for c in range(t.columnCount() - 1):
                t.setColumnWidth(c, 70)

        def btns(add, rem):
            a, r = QPushButton("+ Add"), QPushButton("− Remove")
            a.clicked.connect(add)
            r.clicked.connect(rem)
            h = QHBoxLayout()
            h.addWidget(a)
            h.addWidget(r)
            h.addStretch(1)
            return h

        rv = QVBoxLayout()
        rv.addWidget(QLabel("<b>Value ranges</b> – what different values do "
                            "(e.g. 101–150 = Colour fade)"))
        rv.addWidget(self.range_table)
        rv.addLayout(btns(self._add_range, self._rem_range))
        cv = QVBoxLayout()
        lbl = QLabel("<b>Conditional meaning</b> – this channel only does "
                     "something while another channel is in a range "
                     "(e.g. Ch10 = fade rate when Ch9 is 101–150)")
        lbl.setWordWrap(True)
        cv.addWidget(lbl)
        cv.addWidget(self.cond_table)
        cv.addLayout(btns(self._add_cond, self._rem_cond))
        dl = QHBoxLayout(self.detail_box)
        dl.addLayout(rv, 1)
        dl.addLayout(cv, 1)

        right = QVBoxLayout()
        right.addLayout(form)
        right.addWidget(self.ch_table, 3)
        right.addWidget(self.detail_box, 2)
        self.right_w = QWidget()
        self.right_w.setLayout(right)

        split = QSplitter()
        split.addWidget(left_w)
        split.addWidget(self.right_w)
        split.setStretchFactor(1, 1)
        split.setSizes([260, 900])
        lay = QHBoxLayout(self)
        lay.addWidget(split)

    # ------------------------------------------------------------------ data
    def set_show(self, show: Show):
        self.show_data = show
        self.refresh()

    def refresh(self):
        row = max(0, self.list.currentRow())
        self._loading = True
        self.list.clear()
        for p in self.show_data.profiles:
            self.list.addItem(f"{p.name}  ({len(p.channels)} ch)")
        self._loading = False
        if self.show_data.profiles:
            self.list.setCurrentRow(min(row, len(self.show_data.profiles) - 1))
        self._load_profile()

    def _profile(self) -> Profile | None:
        r = self.list.currentRow()
        if self.show_data and 0 <= r < len(self.show_data.profiles):
            return self.show_data.profiles[r]
        return None

    def _channel(self) -> Channel | None:
        p = self._profile()
        r = self.ch_table.currentRow()
        if p and 0 <= r < len(p.channels):
            return p.channels[r]
        return None

    def _emit(self):
        if not self._loading:
            self.changed.emit()

    # ------------------------------------------------------- profile list
    def _on_select_profile(self, _row):
        if not self._loading:
            self._load_profile()

    def _new_profile(self):
        p = Profile("New profile", channels=[Channel(f"Ch {i+1}") for i in range(8)])
        self.show_data.profiles.append(p)
        self.refresh()
        self.list.setCurrentRow(len(self.show_data.profiles) - 1)
        self.name_edit.setFocus()
        self.name_edit.selectAll()
        self._emit()

    def _dup_profile(self):
        p = self._profile()
        if not p:
            return
        q = Profile.from_dict(p.to_dict())
        q.id = new_id()
        q.name = p.name + " (copy)"
        self.show_data.profiles.append(q)
        self.refresh()
        self.list.setCurrentRow(len(self.show_data.profiles) - 1)
        self._emit()

    def _del_profile(self):
        p = self._profile()
        if not p:
            return
        users = [l.name for l in self.show_data.lights if l.profile_id == p.id]
        msg = f"Delete profile '{p.name}'?"
        if users:
            msg += "\n\nUsed by: " + ", ".join(users) + \
                   "\nThose lights will be left without a profile."
        if QMessageBox.question(self, "Delete profile", msg) != QMessageBox.Yes:
            return
        self.show_data.remove_profile(p.id)
        self.refresh()
        self._emit()

    def _export_profile(self):
        p = self._profile()
        if not p:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export profile", f"{p.name}.dmxprofile",
            "DMX profile (*.dmxprofile);;JSON (*.json)")
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"profile": p.to_dict()}, f, indent=1)

    def _import_profile(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import profile(s)", "",
            "Profiles or shows (*.dmxprofile *.dmxshow *.json);;All files (*)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            if "profile" in d:
                found = [Profile.from_dict(d["profile"])]
            else:
                found = [Profile.from_dict(x) for x in d.get("profiles", [])]
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Import failed", str(e))
            return
        existing = {p.id for p in self.show_data.profiles}
        added = 0
        for p in found:
            if p.id in existing:
                p.id = new_id()   # avoid clashes; treat as a separate copy
            self.show_data.profiles.append(p)
            added += 1
        self.refresh()
        self._emit()
        QMessageBox.information(self, "Import", f"Imported {added} profile(s).")

    # ------------------------------------------------------ profile editor
    def _load_profile(self):
        p = self._profile()
        self.right_w.setEnabled(p is not None)
        self._loading = True
        if p is None:
            self.name_edit.clear()
            self.model_edit.clear()
            self.notes_edit.clear()
            self.ch_table.setRowCount(0)
        else:
            self.name_edit.setText(p.name)
            self.model_edit.setText(p.model)
            self.notes_edit.setPlainText(p.notes)
            self.count_spin.setValue(len(p.channels))
            self._fill_ch_table()
        self._loading = False
        if p and p.channels:
            self.ch_table.setCurrentCell(0, 1)
        self._load_channel_details()

    def _fill_ch_table(self):
        p = self._profile()
        was = self._loading
        self._loading = True
        self.ch_table.setRowCount(len(p.channels))
        for i, ch in enumerate(p.channels):
            num = QTableWidgetItem(str(i + 1))
            num.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            num.setTextAlignment(Qt.AlignCenter)
            self.ch_table.setItem(i, 0, num)
            self.ch_table.setItem(i, 1, QTableWidgetItem(ch.name))
            combo = QComboBox()
            combo.addItems(ROLES)
            if ch.role not in ROLES:
                combo.addItem(ch.role)
            combo.setCurrentText(ch.role)
            combo.currentTextChanged.connect(
                lambda text, idx=i: self._on_role(idx, text))
            self.ch_table.setCellWidget(i, 2, combo)
            self._fill_summary(i)
        self._loading = was

    def _fill_summary(self, i: int):
        p = self._profile()
        ch = p.channels[i]
        rs = "; ".join(f"{r.lo}-{r.hi} {r.label}" for r in ch.ranges)
        cs = "; ".join(f"Ch{c.when_channel} {c.lo}-{c.hi} → {c.meaning}"
                       for c in ch.conditions)
        was = self._loading
        self._loading = True
        for col, text in ((3, rs), (4, cs)):
            it = QTableWidgetItem(text)
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            it.setToolTip(text.replace("; ", "\n"))
            self.ch_table.setItem(i, col, it)
        self._loading = was

    def _on_meta(self):
        p = self._profile()
        if self._loading or not p:
            return
        p.name = self.name_edit.text()
        p.model = self.model_edit.text()
        p.notes = self.notes_edit.toPlainText()
        it = self.list.currentItem()
        if it:
            it.setText(f"{p.name}  ({len(p.channels)} ch)")
        self._emit()

    def _on_count(self, n: int):
        p = self._profile()
        if self._loading or not p:
            return
        old = len(p.channels)
        if n < old:
            lost = [c for c in p.channels[n:] if not c.is_blank()]
            if lost and QMessageBox.question(
                    self, "Remove channels",
                    f"Remove channels {n+1}-{old}? Their names and ranges "
                    "will be lost.") != QMessageBox.Yes:
                self._loading = True
                self.count_spin.setValue(old)
                self._loading = False
                return
            del p.channels[n:]
        else:
            p.channels += [Channel(f"Ch {i+1}") for i in range(old, n)]
        self._fill_ch_table()
        self.list.currentItem().setText(f"{p.name}  ({len(p.channels)} ch)")
        self._emit()

    def _on_ch_item(self, item: QTableWidgetItem):
        p = self._profile()
        if self._loading or not p or item.column() != 1:
            return
        p.channels[item.row()].name = item.text()
        self._emit()

    def _on_role(self, idx: int, text: str):
        p = self._profile()
        if self._loading or not p:
            return
        p.channels[idx].role = text
        self._emit()

    # ------------------------------------------------- channel details
    def _load_channel_details(self):
        ch = self._channel()
        self.detail_box.setEnabled(ch is not None)
        r = self.ch_table.currentRow()
        self.detail_box.setTitle(
            f"Channel {r+1}: {ch.name}" if ch else "Selected channel")
        was = self._loading
        self._loading = True
        self.range_table.setRowCount(0)
        self.cond_table.setRowCount(0)
        if ch:
            self.range_table.setRowCount(len(ch.ranges))
            for i, v in enumerate(ch.ranges):
                for c, val in enumerate((v.lo, v.hi, v.label)):
                    self.range_table.setItem(i, c, QTableWidgetItem(str(val)))
            self.cond_table.setRowCount(len(ch.conditions))
            for i, v in enumerate(ch.conditions):
                for c, val in enumerate((v.when_channel, v.lo, v.hi, v.meaning)):
                    self.cond_table.setItem(i, c, QTableWidgetItem(str(val)))
        self._loading = was

    def _after_detail_edit(self):
        self._fill_summary(self.ch_table.currentRow())
        self._emit()

    def _on_range_item(self, item):
        ch = self._channel()
        if self._loading or not ch:
            return
        r = ch.ranges[item.row()]
        if item.column() == 0:
            r.lo = clamp(_int(item.text(), r.lo))
        elif item.column() == 1:
            r.hi = clamp(_int(item.text(), r.hi))
        else:
            r.label = item.text()
        self._after_detail_edit()

    def _on_cond_item(self, item):
        ch = self._channel()
        p = self._profile()
        if self._loading or not ch:
            return
        c = ch.conditions[item.row()]
        col = item.column()
        if col == 0:
            c.when_channel = clamp(_int(item.text(), c.when_channel),
                                   1, max(1, len(p.channels)))
        elif col == 1:
            c.lo = clamp(_int(item.text(), c.lo))
        elif col == 2:
            c.hi = clamp(_int(item.text(), c.hi))
        else:
            c.meaning = item.text()
        self._after_detail_edit()

    def _add_range(self):
        ch = self._channel()
        if not ch:
            return
        lo = (ch.ranges[-1].hi + 1) if ch.ranges else 0
        ch.ranges.append(ValueRange(min(lo, 255), 255, "Describe…"))
        self._load_channel_details()
        self._after_detail_edit()

    def _rem_range(self):
        ch = self._channel()
        r = self.range_table.currentRow()
        if ch and 0 <= r < len(ch.ranges):
            del ch.ranges[r]
            self._load_channel_details()
            self._after_detail_edit()

    def _add_cond(self):
        ch = self._channel()
        if not ch:
            return
        ch.conditions.append(Condition(1, 0, 255, "Describe…"))
        self._load_channel_details()
        self._after_detail_edit()

    def _rem_cond(self):
        ch = self._channel()
        r = self.cond_table.currentRow()
        if ch and 0 <= r < len(ch.conditions):
            del ch.conditions[r]
            self._load_channel_details()
            self._after_detail_edit()
