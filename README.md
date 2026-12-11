# DMX Show Planner

A desktop app for planning light **profiles**, **patch** (DMX addresses),
**scenes** (30 banks × 8) and **chases** (6) for an Obey 40 style DMX
controller. It's written in Python with PySide6 (Qt 6, the same toolkit KDE uses).

## Install on Fedora KDE

```bash
sudo dnf install python3-pyside6
```

Then run it from this folder:

```bash
python3 main.py
```

To add it to the KDE application menu (optional):

```bash
./install_menu_entry.sh
```

> If `python3-pyside6` is ever not available, use a virtual environment instead:
> `python3 -m venv ~/.venvs/dmx && ~/.venvs/dmx/bin/pip install PySide6`
> then run `~/.venvs/dmx/bin/python main.py`.

## How to use it

1. **Profiles**: one per light *model*. Name each channel and give it a
   *Role*. Colour roles (Red/Green/Blue/White/Amber/UV/Dimmer) drive the colour
   preview.
   * *Value ranges* say what values do, e.g. Ch9 `101–150 = Colour fade`.
   * *Conditional meaning* is for channels that only work in a certain
     mode, e.g. Ch10 `= Fade cycle rate` **when Ch9 is 101–150**. The Scenes tab
     then shows the right meaning, or "(no effect in current mode)".
   * Export/Import lets you reuse profiles across shows.
2. **Patch**: add each physical light, choose its profile and start address.
   The table and the controller map show which **Fix button / Page A-B / Fader**
   controls each channel. Overlaps, out-of-range addresses and lights that span
   two Fix buttons are flagged.
3. **Scenes**: pick a bank and scene, then set values with sliders or
   type them in. Every row shows where that fader is on the controller and the
   % position. Copy/Paste/Swap scenes between slots.
4. **Chases**: add steps from any bank/scene. Drag to reorder, and
   double-click a step to open that scene. **Play preview** cycles the
   colour preview at the planned step time.
5. **File → Export cheat sheet** (Ctrl+E) creates a printable HTML page with
   addresses to set on each light, every non-zero fader per scene, and chase
   step lists, to take to the controller.

The app reopens the last show automatically. Shows are saved as `.dmxshow`
files, which are plain JSON, so they're readable and easy to back up or put in git.

## Files (where to make edits)

| File | What's in it |
|---|---|
| `model.py` | Data structures, controller limits (12 fixtures, 16 ch, 30 banks…), validation, example profile. **Start here.** |
| `profiles_tab.py` | Profile editor |
| `patch_tab.py` | Patch table + controller map |
| `scenes_tab.py` | Bank/scene editor with faders |
| `chases_tab.py` | Chase editor + preview |
| `export.py` | HTML cheat sheet |
| `widgets.py` | Colour preview logic and swatch widgets |
| `main.py` | Main window, menus, open/save |

To use a different controller, change the constants at the top of `model.py`.

## Notes / limits

* Scene values are stored **per light**, not per raw DMX address. If you change
  a light's address in the Patch tab, its scene values follow it. (On the real
  desk you'd have to reprogram.)
* The colour preview is a rough guide. It can't simulate built-in programs,
  strobe or colour-cycle modes.
* Swapping scenes doesn't update chases that point at those slots.
