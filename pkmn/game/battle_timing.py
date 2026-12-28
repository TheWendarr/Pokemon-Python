"""Battle scene constants: backdrop palettes, UI colours, animation
timings and battler layout boxes."""
from __future__ import annotations

from .config import SCALE as S

# Battle backdrop palettes by location: (sky, ground). Weather recolours the
# sky on top of this, and the day/night tint is blended over everything.
_BACKDROPS = {
    "field":    ((200, 226, 240), (176, 210, 150)),
    "forest":   ((176, 208, 222), (120, 168, 104)),
    "cave":     ((58, 54, 70),    (96, 86, 80)),
    "water":    ((158, 206, 236), (110, 174, 208)),
    "sand":     ((238, 222, 172), (216, 196, 150)),
    "beach":    ((174, 216, 240), (240, 222, 172)),
    "snow":     ((220, 234, 246), (232, 240, 248)),
    "mountain": ((196, 210, 226), (158, 150, 140)),
    "indoor":   ((150, 140, 158), (182, 166, 150)),
}
_WEATHER_SKY = {
    "rain": (150, 164, 186), "sun": (250, 226, 168),
    "sandstorm": (222, 198, 150), "hail": (214, 230, 240),
    "fog": (206, 212, 220),
}

# UI colours
GREEN = (88, 200, 96)
YELLOW = (232, 200, 64)
RED = (216, 72, 64)
EXP_BLUE = (72, 136, 220)
GRID_TEXT = (196, 202, 216)   # unselected rows on the dark panel

# Animation timings (frames at 60 fps) and battler layout
LUNGE_DUR = 20          # attack lunge: wind-up 0-5, strike 5-9, hold, return
LUNGE_HIT = 9           # ...the contact frame, where the move effect starts
HIT_SHAKE = 16          # frames of the hit reaction (anim.knockback)
CRIT_SHAKE = 10         # frames the screen shakes on a critical hit
FX_STEP_DUR = 48        # status / stat / heal sheet animations
INTRO_FLASH = 14        # intro: overworld flashes white twice
INTRO_CLOSE = 24        # intro: wipe closes over the overworld
INTRO_HOLD = 4          # intro: full black while the battle is built
INTRO_OPEN = 18         # intro: wipe opens onto the battlefield
INTRO_DUR = INTRO_FLASH + INTRO_CLOSE + INTRO_HOLD + INTRO_OPEN
LUNGE_AMP = 10 * S      # pixels of lunge travel (the strike)
FAINT_DUR = 26          # frames for a fainting sprite to sink + fade
FLASH_DUR = 16          # frames a struck sprite blinks (anim.hit_blink)
HP_LERP = 0.2           # HP bar easing factor per frame
HP_SNAP = 0.6           # close enough to call the drain finished
EXP_FILL_DUR = 60       # frames for a full EXP bar sweep (scales by distance)
YES_NO = ("YES", "NO")  # what a question offers
LEVELUP_DUR  = 48       # frames for the blue level-up glow (sine pulse)
THROW_ARC = 14          # frames a thrown ball is in flight (send-out)
THROW_DUR = 34          # send-out: ball flight, burst + materialise
CATCH_FLY = 14          # catch: ball flying at the foe
CATCH_ABSORB = 10       # catch: foe sucked into the ball
CATCH_DROP = 8          # catch: ball drops to the ground
CATCH_THROW_DUR = CATCH_FLY + CATCH_ABSORB + CATCH_DROP
CATCH_SHAKE_DUR = 26    # one visual wobble (no text)
CATCH_CLICK_DUR = 18    # the "click" on a successful catch
CATCH_BREAK_DUR = 18    # the ball bursting open on a failed catch
SKY_FADE = 40           # weather moves: the sky crossfades to the weather's
BALL_D = 12 * S         # pokeball diameter
FOE_BOX = (88 * S, 72 * S)      # most room a foe battler may take
PLAYER_BOX = (116 * S, 88 * S)  # ...and the player's (back) battler
DOUBLE_FOE_BOX = (64 * S, 56 * S)     # doubles: room per foe battler
DOUBLE_PLAYER_BOX = (80 * S, 68 * S)  # ...and per player battler
