"""Animation timing curves from docs/ANIMATIONS.md.

Every function here is pure: it takes a frame count (60 fps) and returns
offsets in art pixels, a fraction or a flag. The drawing code multiplies
by SCALE. Keeping the timing apart from the drawing lets the tests pin
each spec entry to its frames without a screen.
"""
from __future__ import annotations

import math


def ease_out(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return 1 - (1 - u) ** 3


def ease_in(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return u ** 3


# ── 6. shared building blocks ────────────────────────────────────────
HOP_UP, HOP_DOWN, HOP_SQUASH = 5, 5, 2
HOP_DUR = HOP_UP + HOP_DOWN + HOP_SQUASH


def hop(t: int) -> tuple[int, int]:
    """6.3: (lift, squash) in px. Up 4 px easing out over 5 f, down
    easing in over 5 f, then a 1 px squash for 2 f."""
    if t < 0 or t >= HOP_DUR:
        return 0, 0
    if t < HOP_UP:
        return round(4 * ease_out(t / HOP_UP)), 0
    if t < HOP_UP + HOP_DOWN:
        return round(4 * (1 - ease_in((t - HOP_UP) / HOP_DOWN))), 0
    return 0, 1


SPARKLE_DUR = 10


def sparkle(t: int) -> int:
    """6.4: arm length in px of a sparkle star (0 = gone). Pops in at 4
    px, holds 4 f, then loses 1 px every 2 f."""
    if t < 0:
        return 0
    if t < 4:
        return 4
    arm = 4 - (t - 4) // 2 - 1
    return max(0, arm)


RING_DUR = 12


def ring(t: int):
    """6.5: (radius px, width px, alpha 0-255) of a ring burst, or None.
    Radius 4 → 32 easing out over 12 f; thins and fades over the last 4."""
    if t < 0 or t >= RING_DUR:
        return None
    r = 4 + 28 * ease_out(t / (RING_DUR - 1))
    fade = max(0, t - (RING_DUR - 4))
    return round(r), (2 if fade < 2 else 1), int(255 * (1 - fade / 4))


# ── 1.1 battle intro ─────────────────────────────────────────────────
INTRO_FLASH, INTRO_CLOSE, INTRO_HOLD, INTRO_OPEN = 14, 24, 4, 18
INTRO_SLIDE = 28                 # platforms glide in over 42-70
INTRO_SLIDE_PX = 60


def intro_flash_on(t: int) -> bool:
    """Two white flashes: 4 f on, 3 f off, 4 f on, 3 f off."""
    return 0 <= t < 4 or 7 <= t < 11


def shutter(k: float) -> float:
    """Wild shutters ease in: start slow, slam shut."""
    return ease_in(k)


def platform_slide(t_open: int) -> int:
    """px a platform is still away from its resting spot, `t_open` frames
    after the wipe starts to open."""
    if t_open >= INTRO_SLIDE:
        return 0
    return round(INTRO_SLIDE_PX * (1 - ease_out(max(0, t_open) / INTRO_SLIDE)))


# ── 1.3 wild appearance ──────────────────────────────────────────────
WILD_SLIDE, WILD_REVEAL = 20, 12
WILD_DUR = WILD_SLIDE + WILD_REVEAL + HOP_DUR
SILHOUETTE_DIM = 0.3


def wild_reveal(t: int) -> float:
    """Fraction of the sprite (from the top) shown in colour."""
    if t < WILD_SLIDE:
        return 0.0
    return min(1.0, (t - WILD_SLIDE) / WILD_REVEAL)


# ── 1.4 idle breathing ───────────────────────────────────────────────
BREATH = 84                      # one breath
BREATH_IN = (22, 54)             # the chest is up from, until
HEAD_LAG = 7                     # the head follows it, both ways
HOVER = 128                      # one rise and fall of a floating battler
HOVER_PX = 4


def breath(t: int, *, foe: bool = False, asleep: bool = False) -> tuple[int, int]:
    """(chest, head): how many px each is raised, 0 or 1, the head a moment
    after the chest. The foe is half a breath out of phase, and whoever
    sleeps breathes at half speed."""
    if asleep:
        t //= 2
    if foe:
        t += BREATH // 2
    u, (up, down) = t % BREATH, BREATH_IN
    return int(up <= u < down), int(up <= u - HEAD_LAG < down)


def hover(t: int, *, foe: bool = False, asleep: bool = False) -> int:
    """px a floating battler is off the ground, 0 to 4 in a slow sine."""
    if asleep:
        t //= 2
    if foe:
        t += HOVER // 2
    return round(HOVER_PX / 2 * (1 - math.cos(2 * math.pi * t / HOVER)))


# ── 1.6 taking a hit ─────────────────────────────────────────────────
HIT_STOP = 2
HIT_DUR = 16
CRIT_SHAKE = 10


def knockback(since: int) -> int:
    """Horizontal px away from the attacker: none during the 2 f hit
    stop, then ±3 alternating every 2 f, decaying to ±1 by frame 16."""
    if since < HIT_STOP or since >= HIT_DUR:
        return 0
    u = (since - HIT_STOP) / (HIT_DUR - HIT_STOP)
    amp = max(1, round(3 - 2 * u))
    return amp if ((since - HIT_STOP) // 2) % 2 == 0 else -amp


def hit_blink(since: int) -> bool:
    """True on the frames the target is hidden: 3-5, 8-10, 13-15."""
    return any(a <= since < b for a, b in ((3, 6), (8, 11), (13, 16)))


def hit_tint(since: int) -> bool:
    """Super-effective hits flash pure white for 2 f after the hit stop."""
    return HIT_STOP <= since < HIT_STOP + 2


def crit_shake(since: int) -> int:
    """Vertical screen offset in px on a critical hit: ±2 for 10 f."""
    if not 0 <= since < CRIT_SHAKE:
        return 0
    return 2 if (since // 2) % 2 == 0 else -2


def crit_flash(since: int) -> bool:
    return since == 0


# ── 1.9 recall ───────────────────────────────────────────────────────
RECALL_DUR = 24


def recall(t: int) -> tuple[float, float]:
    """(beam reach 0-1, creature scale 0-1). The beam shoots out over
    0-10 and retracts over 18-24; the creature shrinks over 6-18."""
    if t < 10:
        beam = ease_out(t / 10)
    elif t < 18:
        beam = 1.0
    else:
        beam = 1 - ease_in((t - 18) / 6)
    if t < 6:
        scale = 1.0
    elif t < 18:
        scale = 1 - ease_in((t - 6) / 12)
    else:
        scale = 0.0
    return max(0.0, beam), max(0.0, scale)


# ── 1.12 level up ────────────────────────────────────────────────────
LEVEL_POP_AT, LEVEL_POP_DUR = 6, 8
LEVEL_ARROWS, LEVEL_ARROW_STAGGER, LEVEL_ARROW_RISE = 8, 3, 9


def level_pop(t: int) -> float:
    """Scale of the level number: up to 1.5 and back over 8 f from f 6."""
    u = (t - LEVEL_POP_AT) / LEVEL_POP_DUR
    if not 0 <= u < 1:
        return 1.0
    return 1 + 0.5 * math.sin(math.pi * u)


def level_arrows(t: int) -> list[tuple[int, float]]:
    """(arrow index, rise progress: 0 at the feet, 1 above the head) of
    each up-arrow still in flight; 8 arrows staggered 3 f apart."""
    out = []
    for i in range(LEVEL_ARROWS):
        u = (t - i * LEVEL_ARROW_STAGGER) / LEVEL_ARROW_RISE
        if 0 <= u < 1:
            out.append((i, u))
    return out


# ── 1.13 evolution ───────────────────────────────────────────────────
# The shortest an evolution can be. One with a longer song (evo_times)
# spends the extra time before its last EVO_FAST frames of flicker.
EVO_MOTES, EVO_FLICKER, EVO_WHITE, EVO_EMERGE = 60, 240, 270, 310
EVO_FAST = EVO_FLICKER - EVO_MOTES       # the flicker's last rush
EVO_LAST = 82                            # the last note of the built-in song
EVO_WAVE = 30                            # frames between waves of sparkles


def evo_times(cues=None, length: float | None = None) -> tuple[int, int]:
    """(frame the new shape comes out of the white, frame it is all over)
    of an evolution, so that it resolves with its song. `cues` are the
    seconds at which the song's last chord starts and ends; without them
    the last chord is taken to be the last EVO_LAST frames of a song that
    is `length` seconds long."""
    if cues:
        reveal, end = (round(c * 60) for c in cues)
    elif length:
        end = round(length * 60)
        reveal = end - EVO_LAST
    else:
        reveal = end = 0
    reveal = max(EVO_WHITE, reveal)
    return reveal, max(reveal + EVO_EMERGE - EVO_WHITE, end)


def evo_interval(left: float) -> float:
    """Frames between two changes of the flicker, `left` frames before it
    ends: 12 down to 2 over the last EVO_FAST, slower (up to 30) before."""
    if left > EVO_FAST:
        return min(30.0, 12 + (left - EVO_FAST) / 20)
    return max(2.0, 2 + 10 * left / EVO_FAST)


def evo_flicker(t: int, start: int = EVO_MOTES,
                end: int = EVO_FLICKER) -> tuple[bool, bool]:
    """(white silhouette?, new shape?) at frame t of an evolution that
    flickers from `start` to `end`. The flicker speeds up; in its last
    third the silhouette is the new shape on every other flash."""
    if not start <= t < end:
        return False, False
    # add up the shrinking intervals to find which flash we are in
    n, f = 0, float(start)
    while f + evo_interval(end - f) <= t:
        f += evo_interval(end - f)
        n += 1
    white = n % 2 == 1
    new = white and t >= end - (end - start) / 3 and (n // 2) % 2 == 1
    return white, new


def evo_motes(t: int, n: int = 12, end: int = EVO_FLICKER) -> list:
    """(angle, distance 0-1) of light motes drifting in, wave after wave
    until the last rush of a flicker that stops at `end`."""
    if not 0 <= t < end - EVO_FAST:
        return []
    t %= EVO_MOTES
    out = []
    for i in range(n):
        start = (i * 5) % 30
        u = (t - start) / 30
        if 0 <= u < 1:
            out.append((i * 2 * math.pi / n, 1 - ease_in(u)))
    return out


# ── 1.14 trading places (Ally Switch) ────────────────────────────────
SWAP_DUR = 26


def swap(t: int) -> float:
    """How far two partners are on the way to each other's place, 0-1:
    slow off the mark, fast past each other, slow to a stop."""
    u = max(0.0, min(1.0, t / SWAP_DUR))
    return u * u * (3 - 2 * u)


# ── 2.4 multi-hit, miss, no effect ───────────────────────────────────
MULTI_HIT_GAP = 10
DODGE_DUR = 10


def dodge(t: int) -> int:
    """px a missed target steps aside: out to 4 and back over 10 f."""
    if not 0 <= t < DODGE_DUR:
        return 0
    return round(4 * math.sin(math.pi * t / DODGE_DUR))


# ── 3.3 ability and item banners ─────────────────────────────────────
BANNER_IN, BANNER_HOLD, BANNER_OUT = 8, 60, 8
BANNER_DUR = BANNER_IN + BANNER_HOLD + BANNER_OUT


def banner(t: int) -> float:
    """How far a banner is slid out (0 hidden, 1 fully out)."""
    if t < 0 or t >= BANNER_DUR:
        return 0.0
    if t < BANNER_IN:
        return ease_out(t / BANNER_IN)
    if t < BANNER_IN + BANNER_HOLD:
        return 1.0
    return 1 - ease_in((t - BANNER_IN - BANNER_HOLD) / BANNER_OUT)


# ── 3.4 / 4.11 weather ───────────────────────────────────────────────
GUST_DUR = 40


def gust(t: int) -> float:
    """Extra particle density (0-1) during a 40 f gust."""
    if not 0 <= t < GUST_DUR:
        return 0.0
    return math.sin(math.pi * t / GUST_DUR)


# ── 4. overworld ─────────────────────────────────────────────────────
BUMP_DUR = 6
LAND_SQUASH = 4
GRASS_RUSTLE = 8
GRASS_HIDE = 4                   # px of the player hidden in tall grass


def bump(t: int) -> int:
    """1 px toward the wall and back over 6 f (t counts up from 0)."""
    return 1 if 1 <= t < BUMP_DUR - 1 else 0


def land_squash(t: int) -> int:
    """1 px down for 4 f after a ledge landing."""
    return 1 if 0 <= t < LAND_SQUASH else 0


def rustle(t: int) -> int:
    """px the grass blades lean toward the direction of travel."""
    return 1 if 0 <= t < GRASS_RUSTLE // 2 else 0


# ── 5. interface ─────────────────────────────────────────────────────
MENU_OPEN, MENU_CLOSE = 6, 4
MENU_MIN_H = 8                   # px a panel unfolds from


def unfold(t: int, closing: bool = False) -> float:
    """Height fraction of a panel opening (6 f, ease out) or closing (4 f,
    reverse). 1.0 means fully open; contents show only then."""
    if closing:
        return 1 - ease_out(min(1.0, max(0, t) / MENU_CLOSE))
    return ease_out(min(1.0, max(0, t) / MENU_OPEN))


def unfold_height(full: int, k: float, min_h: int) -> int:
    """Panel height for unfold fraction k, growing from min_h."""
    if k >= 1:
        return full
    return max(1, round(min_h + (full - min_h) * k))


LOW_HP_PULSE, LOW_HP_BEEP = 20, 40


def low_hp_pulse(t: int) -> float:
    """0-1 lightening of a red HP bar on a 20 f cycle."""
    return 0.5 - 0.5 * math.cos(2 * math.pi * (t % LOW_HP_PULSE) / LOW_HP_PULSE)


def low_hp_beep(t: int) -> bool:
    return t % LOW_HP_BEEP == 0
