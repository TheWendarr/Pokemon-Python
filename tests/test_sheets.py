"""pkmn/kit/sheets.py: blob masks and sheet painters."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

from pkmn.kit import art, sheets  # noqa: E402


def test_blob_layout_covers_every_canonical_mask():
    masks = {sheets.canonical(m) for m in range(256)}
    assert len(masks) == 47
    assert masks == set(sheets.BLOB_47)
    assert len(set(sheets.BLOB_47.values())) == 47


def test_from_kit_mask():
    assert sheets.from_kit_mask(0) == 255                 # all same
    everything = art.N | art.E | art.S_ | art.W
    assert sheets.from_kit_mask(everything) == 0          # island
    # path running north-south: east and west differ
    m = sheets.from_kit_mask(art.E | art.W)
    assert m == sheets.TOP | sheets.BOT
    # inner corner: only the NE diagonal differs
    m = sheets.from_kit_mask(art.NE)
    assert m == 255 & ~sheets.TR


def test_sheet_painters(tmp_path):
    sheet = pygame.Surface((64, 32), pygame.SRCALPHA)
    sheet.fill((10, 20, 30), (0, 0, 16, 16))
    sheet.fill((200, 0, 0), (16, 0, 16, 16))
    pygame.image.save(sheet, str(tmp_path / "s.png"))
    S = sheets.Sheets(str(tmp_path))
    s = pygame.Surface((16, 16))
    S.fill("s.png", 0, 0)(s)
    assert s.get_at((8, 8))[:3] == (10, 20, 30)
    name = S.recolor("s.png", "s2", {(10, 20, 30): (1, 2, 3)})
    S.fill(name, 0, 0)(s)
    assert s.get_at((8, 8))[:3] == (1, 2, 3)
    S.prop("s.png", 1, 0)(s, lambda t: t.fill((0, 0, 0)))
    assert s.get_at((8, 8))[:3] == (200, 0, 0)
    tree = S.tree("s.png", 0, 0)
    assert tree.sprite(True).get_size() == (32, 40)
    assert tree.small().get_width() == 16          # trimmed, then halved


def test_quad_autotile(tmp_path):
    # a 5x3 RPG Maker block: patch red, every cell solid except the
    # outer ring of the 3x3 (transparent, so the ground shows)
    sheet = pygame.Surface((80, 48), pygame.SRCALPHA)
    sheet.fill((200, 0, 0), (16, 16, 16, 16))          # centre
    pygame.image.save(sheet, str(tmp_path / "q.png"))
    S = sheets.Sheets(str(tmp_path))
    paint = S.quad("q.png", 0, 0, under=lambda t: t.fill((0, 90, 0)))
    s = pygame.Surface((16, 16))
    paint(s, 255)
    assert s.get_at((8, 8))[:3] == (200, 0, 0)
    paint(s, 0)                                        # island: outer corners
    assert s.get_at((8, 8))[:3] == (0, 90, 0)
