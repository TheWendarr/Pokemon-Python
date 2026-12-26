"""What battlers do while nothing happens (docs/ANIMATIONS.md 1.4).

A sprite is one still picture, so the movement is made from its rows: the
chest rises a pixel and the head follows a moment later, by repeating one
row of pixels at the waist and one at the neck. Nothing is rescaled, so no
pixel changes size, and the feet stay where they are. Creatures that float
have no feet to plant: they drift up and down over a shadow instead.
"""
from __future__ import annotations

import pygame

from . import anim
from .config import SCALE as S

# Where the chest and the head end, as fractions of the height from the top.
CREATURE = (0.38, 0.68)
PERSON = (0.20, 0.42)

# Species drawn in the air. Being able to fly isn't enough: Pidgey stands.
FLOATERS = frozenset("""
butterfree beedrill zubat golbat crobat venomoth magnemite magneton
magnezone gastly haunter koffing weezing articuno zapdos moltres mew
hoppip skiploom jumpluff yanma yanmega misdreavus mismagius unown gligar
gliscor mantine mantyke lugia ho-oh celebi beautifly dustox masquerain
ninjask shedinja volbeat illumise vibrava flygon altaria lunatone solrock
baltoy claydol castform shuppet duskull chimecho chingling glalie
froslass beldum metang latias latios rayquaza jirachi deoxys mothim
combee wingull vespiquen drifloon drifblim bronzor bronzong rotom uxie mesprit
azelf cresselia darkrai woobat swoobat sigilyph yamask
solosis duosion reuniclus vanillite vanillish vanilluxe
emolga frillish jellicent tynamo eelektrik klink klang klinklang elgyem
beheeyem lampent chandelure cryogonal volcarona hydreigon victini
tornadus thundurus landorus
""".split())


def floats(species_id: str) -> bool:
    """Forms count as their species ("deoxys-normal")."""
    return not FLOATERS.isdisjoint((species_id, species_id.partition("-")[0]))


_poses: dict[tuple, tuple] = {}


def pose(img: pygame.Surface, chest: int, head: int,
         build: tuple = CREATURE) -> pygame.Surface:
    """`img` with the chest and the head `chest` and `head` art pixels
    higher than it was drawn: that much taller, feet at the bottom."""
    up = chest + head
    if up <= 0:
        return img
    key = (id(img), chest, head, build)
    hit = _poses.get(key)
    if hit is not None and hit[0] is img:
        return hit[1]
    w, h = img.get_size()
    neck, waist = (max(S, int(h * f) // S * S) for f in build)
    out = pygame.Surface((w, h + up * S), pygame.SRCALPHA)
    out.blit(img, (0, waist + up * S), (0, waist, w, h - waist))
    for i in range(chest):
        out.blit(img, (0, waist + (head + i) * S), (0, waist - S, w, S))
    out.blit(img, (0, neck + head * S), (0, neck, w, waist - neck))
    for i in range(head):
        out.blit(img, (0, neck + i * S), (0, neck - S, w, S))
    out.blit(img, (0, 0), (0, 0, w, neck))
    if len(_poses) > 128:
        _poses.clear()
    _poses[key] = (img, out)
    return out


def breathe(img: pygame.Surface, t: int, *, foe: bool = False,
            asleep: bool = False, build: tuple = CREATURE) -> pygame.Surface:
    """`img` at frame `t` of its breathing."""
    return pose(img, *anim.breath(t, foe=foe, asleep=asleep), build)


def shadow(surf: pygame.Surface, x: int, y: int, width: int, lift: int) -> None:
    """The shadow under a floating battler, its feet line at (x, y): the
    higher it is, the smaller."""
    w = max(8, width // S * 3 // 5 - lift * 2)
    h = max(3, w // 7)
    key = ("shadow", w, h)
    hit = _poses.get(key)
    if hit is None:
        art = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.ellipse(art, (0, 0, 0, 70), art.get_rect())
        hit = _poses[key] = (None, pygame.transform.scale(art, (w * S, h * S)))
    surf.blit(hit[1], (x - w * S // 2, y - h * S // 2 - S))
