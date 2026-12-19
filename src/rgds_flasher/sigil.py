"""Card sigils: a stable identity for each card, drawn as a glyph with a two-word name ("Coral Hex").

macOS numbers disks in the order they're plugged in, so the same card is disk6 today and disk4 tomorrow.
A sigil follows the card instead: the app keeps a random id in a small file on the card's ROCKNIX (FAT)
partition and derives the glyph and name from it. Every card flashed from the same image has identical
partition UUIDs, so those can't be used. The file needs no password to write, and a flash writes it back,
so a card keeps its sigil across reflashes."""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets

SIGIL_FILE = "rgds-card.json"
_ID_RE = re.compile(r"[0-9a-f]{16}")

# Hues are spaced so neighbours stay distinguishable; names are what people say out loud.
COLORS = [("Ruby", 352), ("Coral", 14), ("Amber", 40), ("Lime", 88), ("Jade", 148),
          ("Teal", 176), ("Azure", 204), ("Cobalt", 228), ("Violet", 266), ("Orchid", 308)]
SHAPES = ["Triangle", "Diamond", "Pentagon", "Hex", "Octagon", "Star", "Ring", "Cross"]
MARKS = ["dot", "ring", "bars", "rays", "chevron"]


def new_id() -> str:
    return secrets.token_hex(8)


def valid_id(card_id) -> bool:
    return isinstance(card_id, str) and bool(_ID_RE.fullmatch(card_id))


def describe(card_id: str) -> dict:
    """The glyph and name for a card id. Deterministic, so the browser and the log agree."""
    h = hashlib.sha256(card_id.encode()).digest()
    color, hue = COLORS[h[0] % len(COLORS)]
    shape = SHAPES[h[1] % len(SHAPES)]
    return {"id": card_id, "name": "%s %s" % (color, shape), "hue": hue, "shape": shape.lower(),
            "mark": MARKS[h[2] % len(MARKS)], "notches": h[3] % 4, "turn": (h[4] % 12) * 30}


def read_card_id(mount: str):
    """The id stored on a mounted ROCKNIX partition, or None."""
    try:
        with open(os.path.join(mount, SIGIL_FILE)) as f:
            card_id = json.load(f).get("id")
    except (OSError, ValueError, AttributeError):
        return None
    return card_id if valid_id(card_id) else None


def write_card_id(mount: str, card_id: str) -> str:
    """Store card_id on a mounted ROCKNIX partition and read it back."""
    if not valid_id(card_id):
        raise ValueError("Bad card id")
    path = os.path.join(mount, SIGIL_FILE)
    with open(path, "w") as f:
        json.dump({"id": card_id, "about": "Written by RG DS Flasher to recognise this card. Safe to delete."}, f)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    if read_card_id(mount) != card_id:
        raise RuntimeError("Wrote the card's sigil but it didn't stick. Try again.")
    return card_id
