"""PC storage: numbered boxes of 30 slots, as in Gen 4 (18 boxes).

`Boxes` keeps every creature where the player put it. It also reads as a
plain sequence of the stored creatures in box order (`len`, iteration,
`boxes[0]`, `append`, `remove`), which is all most of the engine needs.

Storage never refuses a creature: when every slot is taken another box is
added, so a catch or a gift can't be lost.

Whatever goes into a box is healed on the way in (`put`), so damage, status
and spent PP never come out of one.
"""
from __future__ import annotations

from dataclasses import dataclass, field

BOX_COUNT = 18
COLS, ROWS = 6, 5
BOX_SIZE = COLS * ROWS


@dataclass
class Box:
    name: str
    wallpaper: int = 0
    slots: list = field(default_factory=lambda: [None] * BOX_SIZE)

    @property
    def count(self) -> int:
        return sum(m is not None for m in self.slots)


class Boxes:
    def __init__(self, mons=(), count: int = BOX_COUNT):
        self.boxes: list[Box] = []
        self.current = 0                 # the box the PC opens on
        self.resize(count)
        for m in mons:
            self.append(m)

    def resize(self, count: int) -> None:
        """Offer at least `count` boxes (never removes one)."""
        while len(self.boxes) < max(1, count):
            n = len(self.boxes)
            self.boxes.append(Box(f"Box {n + 1}", n % 8))

    # ── as a sequence of creatures ───────────────────────────────────
    def __iter__(self):
        return (m for b in self.boxes for m in b.slots if m is not None)

    def __len__(self) -> int:
        return sum(b.count for b in self.boxes)

    def __getitem__(self, i):
        return list(self)[i]

    def append(self, mon) -> tuple[int, int]:
        """Store in the first free slot, from the current box onward.
        Returns (box, slot)."""
        n = len(self.boxes)
        for k in range(n):
            b = (self.current + k) % n
            slots = self.boxes[b].slots
            if None in slots:
                s = slots.index(None)
                self.put(b, s, mon)
                return b, s
        self.resize(n + 1)
        self.put(n, 0, mon)
        return n, 0

    def put(self, box: int, slot: int, mon) -> None:
        """Fill one slot, or empty it with None."""
        self.boxes[box].slots[slot] = mon
        if mon is not None:
            mon.rest()

    def remove(self, mon) -> None:
        for b in self.boxes:
            for i, m in enumerate(b.slots):
                if m is mon:
                    b.slots[i] = None
                    return
        raise ValueError("not in storage")

    # ── saving ───────────────────────────────────────────────────────
    # The creatures stay a flat list under the save's "pc" key, as they
    # always were; where each one sits is kept beside it.
    def layout(self) -> dict:
        return {"current": self.current,
                "boxes": [[b.name, b.wallpaper] for b in self.boxes],
                "slots": [[bi, si] for bi, b in enumerate(self.boxes)
                          for si, m in enumerate(b.slots) if m is not None]}

    @classmethod
    def restore(cls, mons, layout: dict | None) -> "Boxes":
        """Rebuild from a save. Creatures with no recorded slot (older
        saves) fill the boxes in order, and those saved hurt are healed."""
        layout = layout or {}
        named = layout.get("boxes") or []
        out = cls(count=max(BOX_COUNT, len(named)) if not named else len(named))
        for b, (name, paper) in zip(out.boxes, named):
            b.name, b.wallpaper = str(name), int(paper)
        spots, rest = list(layout.get("slots") or []), []
        for i, m in enumerate(mons):
            bi, si = spots[i] if i < len(spots) else (-1, -1)
            if 0 <= bi < len(out.boxes) and 0 <= si < BOX_SIZE \
                    and out.boxes[bi].slots[si] is None:
                out.put(bi, si, m)
            else:
                rest.append(m)
        for m in rest:
            out.append(m)
        out.current = min(max(0, int(layout.get("current", 0))),
                          len(out.boxes) - 1)
        return out
