#!/usr/bin/env python3
"""DMX Show Planner - plan light profiles, scenes and chases for a
Chauvet Obey 40 style DMX controller.

Run:  python3 main.py [showfile.dmxshow]
"""
from __future__ import annotations

import os
import sys

# make sibling modules importable no matter where we're started from
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QSettings, QUrl
from PySide6.QtGui import QAction, QKeySequence, QDesktopServices, QIcon
from PySide6.QtWidgets import (QApplication, QMainWindow, QTabWidget,
                               QFileDialog, QMessageBox)

from model import Show, new_show_with_example
from profiles_tab import ProfilesTab
from patch_tab import PatchTab
from scenes_tab import ScenesTab
from chases_tab import ChasesTab
from export import export_html

APP_NAME = "DMX Show Planner"
FILE_FILTER = "DMX show (*.dmxshow);;JSON (*.json);;All files (*)"

HELP_TEXT = """
<h3>Workflow</h3>
<ol>
<li><b>Profiles</b> – one per light <i>model</i>. Enter what each channel does
(from the light's manual). Value ranges describe what values do; conditional
meanings describe channels that only matter in a certain mode
(e.g. Ch10 = fade rate while Ch9 is 101–150). Tag colour channels with a
Role to get a colour preview.</li>
<li><b>Patch</b> – add each physical light, pick its profile and DMX start
address. The table shows which Fix button / page / fader controls it and
warns about overlaps.</li>
<li><b>Scenes</b> – pick a Bank (1–30) and Scene (1–8) and set the faders
for every light. Copy/paste scenes between slots.</li>
<li><b>Chases</b> – build up to 6 chases from any Bank/Scene in any order.
Press Play to preview.</li>
<li><b>File → Export cheat sheet</b> – a printable HTML page with every
address, fader position and chase step, to take to the controller.</li>
</ol>
<p>Fader positions: <b>Fix n</b> button selects DMX 16·(n−1)+1 … 16·n.
<b>Page A</b> = channels 1–8 of that block, <b>Page B</b> = 9–16.</p>
"""


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings("dmx-show-planner", "DMXShowPlanner")
        self.path: str | None = None
        self.dirty = False
        self.show_data = Show()

        self.tabs = QTabWidget()
        self.profiles = ProfilesTab()
        self.patch = PatchTab()
        self.scenes = ScenesTab()
        self.chases = ChasesTab()
        self.tabs.addTab(self.profiles, "1 · Profiles")
        self.tabs.addTab(self.patch, "2 · Patch")
        self.tabs.addTab(self.scenes, "3 · Scenes")
        self.tabs.addTab(self.chases, "4 · Chases")
        self.tabs.currentChanged.connect(self._on_tab)
        for t in (self.profiles, self.patch, self.scenes, self.chases):
            t.changed.connect(self._mark_dirty)
        self.chases.open_scene_callback = self._open_scene
        self.setCentralWidget(self.tabs)
        self.statusBar()
        self._build_menu()
        self.resize(1280, 820)
        geo = self.settings.value("geometry")
        if geo is not None:
            self.restoreGeometry(geo)

    # ------------------------------------------------------------- menus
    def _build_menu(self):
        m = self.menuBar().addMenu("&File")

        def act(text, slot, shortcut=None):
            a = QAction(text, self)
            if shortcut:
                a.setShortcut(shortcut)
            a.triggered.connect(slot)
            m.addAction(a)
            return a

        act("&New show", self.new_show, QKeySequence.New)
        act("&Open…", self.open_dialog, QKeySequence.Open)
        act("&Save", self.save, QKeySequence.Save)
        act("Save &as…", self.save_as, QKeySequence.SaveAs)
        m.addSeparator()
        act("&Export cheat sheet (HTML)…", self.export, "Ctrl+E")
        m.addSeparator()
        act("&Quit", self.close, QKeySequence.Quit)

        h = self.menuBar().addMenu("&Help")
        a = QAction("Quick guide", self)
        a.setShortcut("F1")
        a.triggered.connect(lambda: QMessageBox.information(self, "Quick guide", HELP_TEXT))
        h.addAction(a)

    # ------------------------------------------------------------- state
    def load_show(self, show: Show, path: str | None):
        self.show_data = show
        self.path = path
        for t in (self.profiles, self.patch, self.scenes, self.chases):
            t.set_show(show)
        self.dirty = False
        self._update_title()
        if path:
            self.settings.setValue("last_file", path)

    def _mark_dirty(self):
        if not self.dirty:
            self.dirty = True
            self._update_title()

    def _update_title(self):
        name = os.path.basename(self.path) if self.path else "unsaved"
        self.setWindowTitle(f"{'*' if self.dirty else ''}{name} – "
                            f"{self.show_data.title} – {APP_NAME}")

    def _on_tab(self, idx: int):
        # other tabs may have changed profiles / lights -> refresh
        w = self.tabs.widget(idx)
        if w is not self.patch:
            w.refresh()
        else:
            self.patch.refresh()

    def _open_scene(self, bank: int, scene: int):
        self.tabs.setCurrentWidget(self.scenes)
        self.scenes.select(bank, scene)

    # ------------------------------------------------------------- files
    def _confirm_discard(self) -> bool:
        if not self.dirty:
            return True
        r = QMessageBox.question(
            self, APP_NAME, "Save changes to the current show?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.save()
        return r == QMessageBox.Discard

    def new_show(self):
        if self._confirm_discard():
            self.load_show(new_show_with_example(), None)

    def open_dialog(self):
        if not self._confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Open show", self._dir(), FILE_FILTER)
        if path:
            self.open_path(path)

    def open_path(self, path: str) -> bool:
        try:
            self.load_show(Show.load(path), path)
            self.statusBar().showMessage(f"Opened {path}", 4000)
            return True
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Open failed", f"{path}\n\n{e}")
            return False

    def save(self) -> bool:
        if not self.path:
            return self.save_as()
        try:
            self.show_data.save(self.path)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Save failed", str(e))
            return False
        self.dirty = False
        self._update_title()
        self.settings.setValue("last_file", self.path)
        self.statusBar().showMessage(f"Saved {self.path}", 4000)
        return True

    def save_as(self) -> bool:
        default = os.path.join(self._dir(), f"{self.show_data.title}.dmxshow")
        path, _ = QFileDialog.getSaveFileName(self, "Save show", default, FILE_FILTER)
        if not path:
            return False
        if not os.path.splitext(path)[1]:
            path += ".dmxshow"
        self.path = path
        return self.save()

    def export(self):
        base = os.path.splitext(self.path)[0] if self.path else \
            os.path.join(self._dir(), self.show_data.title)
        path, _ = QFileDialog.getSaveFileName(
            self, "Export cheat sheet", base + " - cheat sheet.html",
            "HTML (*.html)")
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            f.write(export_html(self.show_data))
        if QMessageBox.question(self, "Exported",
                                "Cheat sheet saved. Open it in your browser "
                                "(you can print it from there)?") == QMessageBox.Yes:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def _dir(self) -> str:
        if self.path:
            return os.path.dirname(self.path)
        last = self.settings.value("last_file")
        return os.path.dirname(last) if last else os.path.expanduser("~")

    def closeEvent(self, ev):
        if self._confirm_discard():
            self.settings.setValue("geometry", self.saveGeometry())
            ev.accept()
        else:
            ev.ignore()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName("dmx-show-planner")
    app.setWindowIcon(QIcon.fromTheme("lighttable",
                                      QIcon.fromTheme("preferences-desktop-color")))
    w = MainWindow()
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    last = w.settings.value("last_file")
    if args and w.open_path(args[0]):
        pass
    elif last and os.path.exists(last) and w.open_path(last):
        pass
    else:
        w.load_show(new_show_with_example(), None)
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
