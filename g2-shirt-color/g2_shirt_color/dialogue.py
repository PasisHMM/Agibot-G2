"""Name parsing and the sentence the robot says (no speech integration here)."""
from __future__ import annotations

import re

_NAME_RE = re.compile(
    r"\b(?:my name is|my name's|i am|i'm|im|call me|this is)\s+([A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'\-]*)",
    re.IGNORECASE,
)
_NOT_NAMES = {
    "fine", "good", "ok", "okay", "here", "not", "so", "very", "a", "an", "the", "happy",
    "sorry", "great", "well", "back", "just", "from", "your", "going", "looking", "new",
    "sure", "ready", "tired", "hungry", "glad", "excited", "student", "doing",
}


def parse_name(text: str | None) -> str | None:
    """'Hello, my name is anna' -> 'Anna'. Returns None if no name is found."""
    if not text:
        return None
    for m in _NAME_RE.finditer(text):
        word = m.group(1).strip("'-")
        if word and word.lower() not in _NOT_NAMES:
            return word[:1].upper() + word[1:]
    return None


def garment_word(person: dict | None) -> str:
    """'t-shirt' / 'jacket' / 'long-sleeved top' / 'sleeveless top' / 'top' from the garment rules;
    'shirt' when the garment rules did not run (garment.enabled: false, older results)."""
    g = (person or {}).get("garment")
    return g.get("type") or "top" if g else "shirt"


def make_sentence(person: dict | None, name: str | None = None) -> str:
    """Result for the target person (or None) -> short English sentence."""
    greet = f"Hello {name}, nice to meet you!" if name else "Hello!"
    word = garment_word(person)
    if not person or person.get("status") != "ok":
        if name:
            return f"Nice to meet you, {name}! Please step a little closer so I can see you."
        return "Hello! Please step a little closer so I can see you."
    if person.get("pattern"):
        a, b = person.get("color_name"), person.get("second_color")
        colors = f"{a} and {b}" if b else a
        return f"{greet} You have a nice colorful {word} with {colors}."
    color = person["upper_color"]
    if color == "unknown" or person.get("unknown"):
        return f"{greet} I can see you, but I can't tell the color of your {word} reliably from here."
    g = person.get("garment") or {}
    if g.get("type") == "jacket" and g.get("color"):
        color = g["color"]
        inner = g.get("inner_color")
        under = f" over a {inner} top" if inner and inner not in ("unknown", color) else ""
        if not person.get("sure"):
            return f"{greet} I'm not quite sure, but you seem to wear a {color} jacket{under}."
        return f"{greet} You have a nice {color} jacket{under}."
    if not person.get("sure"):
        return f"{greet} I'm not quite sure, but your {word} looks {color}."
    return f"{greet} You have a nice {color} {word}."
