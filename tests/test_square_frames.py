"""Square character sheets: a 128x128 sheet holds 4x4 frames of 32x32
(the Gen 4/5 overworld size); 64x96 sheets keep their 16x24 cells."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

from pkmn.game.assets import Assets  # noqa: E402
from pkmn.game.config import SCALE  # noqa: E402


def _sheet(tmp_path, w, h):
    pygame.init()
    pygame.display.set_mode((1, 1))
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    for r in range(4):                          # a marker pixel per row
        s.set_at((0, r * (h // 4)), (255, 0, r * 60, 255))
    p = tmp_path / "npc-test.png"
    pygame.image.save(s, str(p))
    return str(p)


def test_square_sheet_has_32px_frames(tmp_path):
    frames, fh = Assets._char_sheet(_sheet(tmp_path, 128, 128))
    assert set(frames) == {"down", "up", "left", "right"}
    assert all(len(v) == 4 for v in frames.values())
    assert frames["down"][0].get_size() == (32 * SCALE, 32 * SCALE)
    assert fh == 32 * SCALE


def test_tall_sheet_keeps_16px_frames(tmp_path):
    frames, fh = Assets._char_sheet(_sheet(tmp_path, 64, 96))
    assert all(len(v) == 4 for v in frames.values())
    assert frames["up"][0].get_size() == (16 * SCALE, 24 * SCALE)
    assert fh == 24 * SCALE
