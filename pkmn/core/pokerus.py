"""Pokerus, the harmless virus that doubles the effort a Pokemon gets out
of its battles.

`PokemonState.pokerus` is [] for one that never had it, else [strain,
days left]. At 0 days it is over: it no longer spreads and never comes
back, but the better training stays.
"""
from __future__ import annotations

CHANCE = 3 / 65536              # after each battle
SPREAD = 1 / 3                  # after each battle, to the ones beside it


def lasts(strain: int) -> int:
    """Days a strain stays: 1 to 4."""
    return strain % 4 + 1


def infect(mon, strain: int) -> bool:
    """False if it already had the virus."""
    if mon.pokerus:
        return False
    mon.pokerus = [strain, lasts(strain)]
    return True


def contagious(mon) -> bool:
    return bool(mon.pokerus) and mon.pokerus[1] > 0


def after_battle(party: list, rng) -> list:
    """Someone may catch it, or pass it to a neighbour. Returns who did."""
    if rng.random() < CHANCE and party:
        mon = rng.choice(party)
        return [mon] if infect(mon, rng.randint(1, 15)) else []
    ill, out = [i for i, m in enumerate(party) if contagious(m)], []
    if ill and rng.random() < SPREAD:
        for i in ill:
            for j in (i - 1, i + 1):
                if 0 <= j < len(party) \
                        and infect(party[j], party[i].pokerus[0]):
                    out.append(party[j])
    return out


def days_passed(party: list, days: int) -> None:
    """Only those in the party get over it: a PC box keeps it as it is."""
    for m in party:
        if contagious(m):
            m.pokerus[1] = max(0, m.pokerus[1] - max(0, days))
