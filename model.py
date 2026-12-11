"""
Data model for DMX Show Planner.

Everything here is plain Python (no GUI code), so it is the easiest file to
read first if you want to understand or change how a show is stored.

A show file is JSON. Structure:

    Show
     ├── profiles : list[Profile]      (what each channel of a light model does)
     ├── lights   : list[Light]        (the lights in your rig + their DMX address)
     ├── banks    : 30 x 8 Scene       (channel values per light)
     └── chases   : 6 Chase            (ordered list of Bank/Scene references)
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from typing import Optional

# ---------------------------------------------------------------------------
# Controller limits (Chauvet Obey 40). Change these if you use another desk.
# ---------------------------------------------------------------------------
NUM_FIXTURES = 12            # Fixture buttons on the controller
CHANNELS_PER_FIXTURE = 16    # DMX channels per Fixture button
MAX_ADDRESS = NUM_FIXTURES * CHANNELS_PER_FIXTURE   # = 192
FADERS_PER_PAGE = 8          # physical faders; Page A = ch 1-8, Page B = ch 9-16
NUM_BANKS = 30
SCENES_PER_BANK = 8
NUM_CHASES = 6
FILE_VERSION = 1

# Channel "roles" are optional tags. Colour roles let the program draw a rough
# colour preview of a light; the rest are just for your reference.
ROLES = [
    "Other", "Dimmer", "Red", "Green", "Blue", "White", "Amber", "UV",
    "Strobe", "Mode / Program", "Speed", "Pan", "Tilt", "Gobo", "Zoom",
]


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def clamp(v: int, lo: int = 0, hi: int = 255) -> int:
    return max(lo, min(hi, int(v)))


# ---------------------------------------------------------------------------
# Controller address helpers
# ---------------------------------------------------------------------------
def fixture_button_range(fix: int) -> tuple[int, int]:
    """DMX addresses covered by Fixture button `fix` (1-based)."""
    start = (fix - 1) * CHANNELS_PER_FIXTURE + 1
    return start, start + CHANNELS_PER_FIXTURE - 1


def controller_location(address: int) -> Optional[tuple[int, str, int]]:
    """For a DMX address return (fixture button, page 'A'/'B', fader 1-8),
    or None if the controller can't reach that address."""
    if address < 1 or address > MAX_ADDRESS:
        return None
    i = address - 1
    fix = i // CHANNELS_PER_FIXTURE + 1
    ch16 = i % CHANNELS_PER_FIXTURE + 1
    page = "A" if ch16 <= FADERS_PER_PAGE else "B"
    fader = (ch16 - 1) % FADERS_PER_PAGE + 1
    return fix, page, fader


def location_text(address: int) -> str:
    loc = controller_location(address)
    if loc is None:
        return "out of controller range"
    fix, page, fader = loc
    return f"Fix {fix} · Page {page} · Fader {fader}"


def percent(value: int) -> int:
    return round(value * 100 / 255)


# ---------------------------------------------------------------------------
# Profiles
# ---------------------------------------------------------------------------
@dataclass
class ValueRange:
    """A labelled value range of one channel, e.g. 101-150 = 'Colour fade'."""
    lo: int = 0
    hi: int = 255
    label: str = ""

    def to_dict(self):
        return {"lo": self.lo, "hi": self.hi, "label": self.label}

    @classmethod
    def from_dict(cls, d):
        return cls(d.get("lo", 0), d.get("hi", 255), d.get("label", ""))


@dataclass
class Condition:
    """This channel only means `meaning` while channel `when_channel` is
    between lo and hi. E.g. Ch10 = 'Fade cycle rate' when Ch9 is 101-150."""
    when_channel: int = 1
    lo: int = 0
    hi: int = 255
    meaning: str = ""

    def to_dict(self):
        return {"when_channel": self.when_channel, "lo": self.lo,
                "hi": self.hi, "meaning": self.meaning}

    @classmethod
    def from_dict(cls, d):
        return cls(d.get("when_channel", 1), d.get("lo", 0),
                   d.get("hi", 255), d.get("meaning", ""))


@dataclass
class Channel:
    name: str = ""
    role: str = "Other"
    ranges: list[ValueRange] = field(default_factory=list)
    conditions: list[Condition] = field(default_factory=list)

    def to_dict(self):
        return {"name": self.name, "role": self.role,
                "ranges": [r.to_dict() for r in self.ranges],
                "conditions": [c.to_dict() for c in self.conditions]}

    @classmethod
    def from_dict(cls, d):
        return cls(d.get("name", ""), d.get("role", "Other"),
                   [ValueRange.from_dict(x) for x in d.get("ranges", [])],
                   [Condition.from_dict(x) for x in d.get("conditions", [])])

    def is_blank(self) -> bool:
        return not self.name and not self.ranges and not self.conditions


@dataclass
class Profile:
    """The channel layout of one light model (baked into its firmware)."""
    name: str = "New profile"
    model: str = ""
    notes: str = ""
    channels: list[Channel] = field(default_factory=list)
    id: str = field(default_factory=new_id)

    def to_dict(self):
        return {"id": self.id, "name": self.name, "model": self.model,
                "notes": self.notes,
                "channels": [c.to_dict() for c in self.channels]}

    @classmethod
    def from_dict(cls, d):
        return cls(d.get("name", ""), d.get("model", ""), d.get("notes", ""),
                   [Channel.from_dict(x) for x in d.get("channels", [])],
                   d.get("id") or new_id())

    def describe(self, ch: int, value: int, values: dict[int, int]) -> str:
        """Human meaning of channel `ch` (1-based) at `value`, given the
        light's other channel values (needed for conditional channels)."""
        if ch < 1 or ch > len(self.channels):
            return ""
        c = self.channels[ch - 1]
        parts = [r.label for r in c.ranges if r.lo <= value <= r.hi and r.label]
        if c.conditions:
            active = [k for k in c.conditions
                      if k.lo <= values.get(k.when_channel, 0) <= k.hi]
            if active:
                parts += [f"{k.meaning}  [Ch{k.when_channel} {k.lo}-{k.hi}]"
                          for k in active]
            else:
                parts.append("(no effect in current mode)")
        return " · ".join(parts)


# ---------------------------------------------------------------------------
# Lights (patch)
# ---------------------------------------------------------------------------
@dataclass
class Light:
    name: str = "Light"
    profile_id: str = ""
    address: int = 1
    notes: str = ""
    id: str = field(default_factory=new_id)

    def to_dict(self):
        return {"id": self.id, "name": self.name, "profile_id": self.profile_id,
                "address": self.address, "notes": self.notes}

    @classmethod
    def from_dict(cls, d):
        return cls(d.get("name", ""), d.get("profile_id", ""),
                   d.get("address", 1), d.get("notes", ""),
                   d.get("id") or new_id())


# ---------------------------------------------------------------------------
# Scenes and chases
# ---------------------------------------------------------------------------
@dataclass
class Scene:
    name: str = ""
    notes: str = ""
    # values[light_id][channel_number] = 0-255. Missing entries mean 0.
    values: dict[str, dict[int, int]] = field(default_factory=dict)

    def get(self, light_id: str, ch: int) -> int:
        return self.values.get(light_id, {}).get(ch, 0)

    def set(self, light_id: str, ch: int, value: int):
        value = clamp(value)
        lv = self.values.setdefault(light_id, {})
        if value == 0:
            lv.pop(ch, None)
            if not lv:
                self.values.pop(light_id, None)
        else:
            lv[ch] = value

    def light_values(self, light_id: str) -> dict[int, int]:
        return dict(self.values.get(light_id, {}))

    def is_used(self) -> bool:
        return bool(self.name or self.notes or self.values)

    def copy(self) -> "Scene":
        return Scene.from_dict(self.to_dict())

    def to_dict(self):
        return {"name": self.name, "notes": self.notes,
                "values": {lid: {str(ch): v for ch, v in chans.items()}
                           for lid, chans in self.values.items()}}

    @classmethod
    def from_dict(cls, d):
        vals = {lid: {int(ch): int(v) for ch, v in chans.items()}
                for lid, chans in d.get("values", {}).items()}
        return cls(d.get("name", ""), d.get("notes", ""), vals)


@dataclass
class ChaseStep:
    bank: int = 1    # 1-based
    scene: int = 1   # 1-based

    def to_dict(self):
        return {"bank": self.bank, "scene": self.scene}

    @classmethod
    def from_dict(cls, d):
        return cls(d.get("bank", 1), d.get("scene", 1))


@dataclass
class Chase:
    name: str = ""
    notes: str = ""
    step_time: float = 1.0   # seconds per step (preview + planning only)
    steps: list[ChaseStep] = field(default_factory=list)

    def is_used(self) -> bool:
        return bool(self.name or self.notes or self.steps)

    def to_dict(self):
        return {"name": self.name, "notes": self.notes,
                "step_time": self.step_time,
                "steps": [s.to_dict() for s in self.steps]}

    @classmethod
    def from_dict(cls, d):
        return cls(d.get("name", ""), d.get("notes", ""),
                   float(d.get("step_time", 1.0)),
                   [ChaseStep.from_dict(x) for x in d.get("steps", [])])


# ---------------------------------------------------------------------------
# Show
# ---------------------------------------------------------------------------
@dataclass
class Show:
    title: str = "Untitled show"
    notes: str = ""
    profiles: list[Profile] = field(default_factory=list)
    lights: list[Light] = field(default_factory=list)
    banks: list[list[Scene]] = field(default_factory=lambda: [
        [Scene() for _ in range(SCENES_PER_BANK)] for _ in range(NUM_BANKS)])
    chases: list[Chase] = field(default_factory=lambda: [
        Chase() for _ in range(NUM_CHASES)])

    # ----- lookups -----
    def profile(self, profile_id: str) -> Optional[Profile]:
        return next((p for p in self.profiles if p.id == profile_id), None)

    def light(self, light_id: str) -> Optional[Light]:
        return next((l for l in self.lights if l.id == light_id), None)

    def scene(self, bank: int, scene: int) -> Scene:
        """1-based bank and scene numbers."""
        return self.banks[bank - 1][scene - 1]

    def channel_count(self, light: Light) -> int:
        p = self.profile(light.profile_id)
        return len(p.channels) if p else 0

    def next_free_address(self) -> int:
        """Start of the first Fixture button not used by any light."""
        used = set()
        for l in self.lights:
            for a in range(l.address, l.address + max(1, self.channel_count(l))):
                used.add(a)
        for fix in range(1, NUM_FIXTURES + 1):
            s, e = fixture_button_range(fix)
            if not any(a in used for a in range(s, e + 1)):
                return s
        return 1

    def remove_light(self, light_id: str):
        self.lights = [l for l in self.lights if l.id != light_id]
        for bank in self.banks:
            for sc in bank:
                sc.values.pop(light_id, None)

    def remove_profile(self, profile_id: str):
        self.profiles = [p for p in self.profiles if p.id != profile_id]
        for l in self.lights:
            if l.profile_id == profile_id:
                l.profile_id = ""

    # ----- validation -----
    def patch_issues(self) -> dict[str, list[str]]:
        """Warnings for each light id (overlaps, out of range, etc.)."""
        issues: dict[str, list[str]] = {l.id: [] for l in self.lights}
        spans = {}
        for l in self.lights:
            n = self.channel_count(l)
            if not self.profile(l.profile_id):
                issues[l.id].append("No profile selected")
                continue
            start, end = l.address, l.address + n - 1
            spans[l.id] = (start, end)
            if start < 1 or end > MAX_ADDRESS:
                issues[l.id].append(
                    f"Uses DMX {start}-{end}; controller only reaches 1-{MAX_ADDRESS}")
            first = controller_location(start)
            last = controller_location(min(end, MAX_ADDRESS))
            if first and last and first[0] != last[0]:
                issues[l.id].append(
                    f"Spans Fix {first[0]} and Fix {last[0]} buttons")
            if first and (start - 1) % CHANNELS_PER_FIXTURE != 0:
                issues[l.id].append(
                    "Not aligned to a Fix button start (Ch1 isn't on Fader 1)")
        ids = list(spans)
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                (s1, e1), (s2, e2) = spans[a], spans[b]
                if s1 <= e2 and s2 <= e1:
                    na, nb = self.light(a).name, self.light(b).name
                    issues[a].append(f"OVERLAPS with '{nb}'")
                    issues[b].append(f"OVERLAPS with '{na}'")
        if len(self.lights) > NUM_FIXTURES:
            for l in self.lights[NUM_FIXTURES:]:
                issues[l.id].append(f"More than {NUM_FIXTURES} lights in patch")
        return issues

    # ----- (de)serialisation -----
    def to_dict(self):
        return {
            "file_version": FILE_VERSION,
            "app": "DMX Show Planner",
            "title": self.title,
            "notes": self.notes,
            "profiles": [p.to_dict() for p in self.profiles],
            "lights": [l.to_dict() for l in self.lights],
            "banks": [[s.to_dict() for s in bank] for bank in self.banks],
            "chases": [c.to_dict() for c in self.chases],
        }

    @classmethod
    def from_dict(cls, d):
        show = cls(d.get("title", "Untitled show"), d.get("notes", ""),
                   [Profile.from_dict(x) for x in d.get("profiles", [])],
                   [Light.from_dict(x) for x in d.get("lights", [])])
        for b, bank in enumerate(d.get("banks", [])[:NUM_BANKS]):
            for s, sc in enumerate(bank[:SCENES_PER_BANK]):
                show.banks[b][s] = Scene.from_dict(sc)
        for i, c in enumerate(d.get("chases", [])[:NUM_CHASES]):
            show.chases[i] = Chase.from_dict(c)
        return show

    def save(self, path: str):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=1)

    @classmethod
    def load(cls, path: str) -> "Show":
        with open(path, encoding="utf-8") as f:
            return cls.from_dict(json.load(f))


# ---------------------------------------------------------------------------
# Example content for a brand-new show
# ---------------------------------------------------------------------------
def example_profile() -> Profile:
    """An example 10-channel RGBW light, similar to the one described.
    Edit it to match your light's manual."""
    R = ValueRange
    ch = [
        Channel("Red", "Red", [R(0, 255, "Red intensity")]),
        Channel("Green", "Green", [R(0, 255, "Green intensity")]),
        Channel("Blue", "Blue", [R(0, 255, "Blue intensity")]),
        Channel("White", "White", [R(0, 255, "White intensity")]),
        Channel("Master dimmer", "Dimmer", [R(0, 255, "Overall brightness")]),
        Channel("Strobe", "Strobe", [R(0, 9, "No strobe"),
                                     R(10, 255, "Strobe slow → fast")]),
        Channel("Unused", "Other"),
        Channel("Unused", "Other"),
        Channel("Colour mode", "Mode / Program", [
            R(0, 50, "Manual (use Ch1-4)"),
            R(51, 100, "Colour jump"),
            R(101, 150, "Colour fade"),
            R(151, 200, "Colour pulse"),
            R(201, 255, "Sound active"),
        ]),
        Channel("Mode speed", "Speed", [R(0, 255, "slow → fast")], [
            Condition(9, 51, 100, "Jump speed"),
            Condition(9, 101, 150, "Fade cycle rate"),
            Condition(9, 151, 200, "Pulse speed"),
            Condition(9, 201, 255, "Sound sensitivity"),
        ]),
    ]
    return Profile("Example RGBW Par (10ch)", "Edit me to match your light",
                   "Example profile - check your light's manual and adjust.",
                   ch)


def new_show_with_example() -> Show:
    show = Show()
    p = example_profile()
    show.profiles.append(p)
    show.lights.append(Light("Par 1", p.id, 1))
    show.lights.append(Light("Par 2", p.id, 17))
    return show
