"""Export a printable HTML 'cheat sheet' for programming the controller."""
from __future__ import annotations

from html import escape

from model import (Show, NUM_BANKS, SCENES_PER_BANK, location_text, percent)
from widgets import light_color


def _swatch(show, scene, light) -> str:
    c = light_color(show, scene, light)
    if c is None:
        return ""
    return (f'<span class="sw" style="background:{c.name()}"></span>')


def export_html(show: Show) -> str:
    e = escape
    out = [f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<title>{e(show.title)} – DMX cheat sheet</title>
<style>
body {{ font-family: sans-serif; font-size: 11pt; margin: 2em; color:#111 }}
h1 {{ margin-bottom: 0 }} h2 {{ border-bottom: 2px solid #444; margin-top: 1.6em }}
table {{ border-collapse: collapse; margin: .4em 0 1em }}
td, th {{ border: 1px solid #aaa; padding: 2px 8px; text-align: left; vertical-align: top }}
th {{ background: #eee }}
.scene {{ page-break-inside: avoid; margin-bottom: 1em }}
.sw {{ display:inline-block; width:1em; height:1em; border:1px solid #666;
       border-radius:50%; vertical-align:middle; margin-left:.3em }}
.muted {{ color:#777 }}
</style></head><body>
<h1>{e(show.title)}</h1><p class="muted">{e(show.notes).replace(chr(10), '<br>')}</p>
<h2>Patch</h2>
<table><tr><th>Light</th><th>Profile</th><th>Set address on light</th>
<th>DMX range</th><th>Ch 1 on controller</th></tr>"""]
    for l in show.lights:
        p = show.profile(l.profile_id)
        n = len(p.channels) if p else 0
        out.append(f"<tr><td>{e(l.name)}</td><td>{e(p.name) if p else '-'}</td>"
                   f"<td><b>{l.address:03d}</b></td>"
                   f"<td>{l.address}-{l.address+n-1}</td>"
                   f"<td>{location_text(l.address)}</td></tr>")
    out.append("</table>")

    # profiles
    out.append("<h2>Profiles</h2>")
    for p in show.profiles:
        out.append(f"<h3>{e(p.name)} <span class='muted'>{e(p.model)}</span></h3>"
                   "<table><tr><th>Ch</th><th>Name</th><th>Values</th></tr>")
        for i, ch in enumerate(p.channels, 1):
            vals = "<br>".join(f"{r.lo}-{r.hi}: {e(r.label)}" for r in ch.ranges)
            conds = "<br>".join(
                f"<i>when Ch{c.when_channel} {c.lo}-{c.hi}: {e(c.meaning)}</i>"
                for c in ch.conditions)
            out.append(f"<tr><td>{i}</td><td>{e(ch.name)}</td>"
                       f"<td>{vals}{'<br>' if vals and conds else ''}{conds}</td></tr>")
        out.append("</table>")

    # scenes
    out.append("<h2>Scenes</h2><p class='muted'>Only non-zero channels are "
               "listed - every other fader is at 0. % = fader position.</p>")
    for b in range(1, NUM_BANKS + 1):
        for n in range(1, SCENES_PER_BANK + 1):
            sc = show.scene(b, n)
            if not sc.is_used():
                continue
            out.append(f"<div class='scene'><h3>Bank {b} · Scene {n}"
                       f"{' – ' + e(sc.name) if sc.name else ''}</h3>")
            if sc.notes:
                out.append(f"<p class='muted'>{e(sc.notes)}</p>")
            out.append("<table><tr><th>Light</th><th>Controller</th>"
                       "<th>Channel</th><th>Value</th><th>Meaning</th></tr>")
            any_rows = False
            for l in show.lights:
                p = show.profile(l.profile_id)
                vals = sc.light_values(l.id)
                if not p or not vals:
                    continue
                first = True
                for ch in sorted(vals):
                    if ch > len(p.channels):
                        continue
                    v = vals[ch]
                    name_cell = (f"{e(l.name)}{_swatch(show, sc, l)}" if first else "")
                    out.append(
                        f"<tr><td>{name_cell}</td>"
                        f"<td>{location_text(l.address + ch - 1)}</td>"
                        f"<td>Ch{ch} {e(p.channels[ch-1].name)}</td>"
                        f"<td><b>{v}</b> ({percent(v)}%)</td>"
                        f"<td>{e(p.describe(ch, v, vals))}</td></tr>")
                    first = False
                    any_rows = True
            if not any_rows:
                out.append("<tr><td colspan=5 class='muted'>All channels at 0 "
                           "(blackout)</td></tr>")
            out.append("</table></div>")

    # chases
    out.append("<h2>Chases</h2>")
    for i, c in enumerate(show.chases, 1):
        if not c.is_used():
            continue
        out.append(f"<h3>Chase {i}{' – ' + e(c.name) if c.name else ''}</h3>")
        out.append(f"<p class='muted'>{len(c.steps)} steps · planned "
                   f"{c.step_time:g} s/step · cycle ≈ "
                   f"{c.step_time * len(c.steps):.1f} s"
                   f"{'<br>' + e(c.notes) if c.notes else ''}</p>")
        out.append("<table><tr><th>Step</th><th>Bank</th><th>Scene</th>"
                   "<th>Name</th></tr>")
        for k, st in enumerate(c.steps, 1):
            sc = show.scene(st.bank, st.scene)
            out.append(f"<tr><td>{k}</td><td>{st.bank}</td><td>{st.scene}</td>"
                       f"<td>{e(sc.name)}</td></tr>")
        out.append("</table>")
    out.append("</body></html>")
    return "\n".join(out)
