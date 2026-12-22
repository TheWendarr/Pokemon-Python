"""The trainer card: who the player is and how far they have come. A turns
it over to the badges."""
from __future__ import annotations

import os

import pygame

from ..config import A, B, LEFT, LOGICAL_H, LOGICAL_W, RIGHT, SCALE as S
from ..dialog import BOX_BORDER, draw_panel, PANEL_DARK
from ..save import format_playtime
from ..scene import Scene

# The card's colour by the variable `card_stars`: a script adds one for
# every great deed (the League, a full Pokedex, ...).
COLORS = ((62, 92, 140), (58, 122, 92), (150, 88, 52), (124, 134, 150),
          (168, 134, 44), (44, 44, 56))
INK, FAINT = (248, 250, 255), (206, 216, 232)
SLOTS = 8                       # places for badges, at least


def badge_order(game) -> list[str]:
    """Every badge there is a place for: the manifest's `badges`, then any
    others the player has; "" fills the row up."""
    own = [str(b) for b in game.manifest.get("badges") or []]
    own += sorted(b for b in game.state.badges if b not in own)
    return own + [""] * (SLOTS - len(own))


class TrainerCardScene(Scene):
    def __init__(self, game):
        super().__init__(game)
        self.back = False
        self._art: dict = {}

    def handle(self, inp) -> None:
        if B in inp.pressed:
            self.game.audio.play_sfx("menu_back")
            self.game.pop()
        elif inp.pressed & {A, LEFT, RIGHT}:
            self.game.audio.play_sfx("menu_select")
            self.back = not self.back

    def rows(self) -> list[tuple[str, str]]:
        st = self.game.state
        out = [("NAME", st.player_name or "PLAYER"),
               ("ID No.", f"{st.trainer_id:05d}"), ("MONEY", f"${st.money}")]
        if self.game.feature("pokedex"):
            out.append(("POKEDEX", str(len(st.caught))))
        out.append(("TIME", format_playtime(st.playtime)))
        if st.started:
            out.append(("STARTED", st.started))
        return out

    def draw(self, surf) -> None:
        font, big = self.game.assets.font, self.game.assets.font_big
        stars = max(0, min(len(COLORS) - 1,
                           int(self.game.state.vars.get("card_stars", 0))))
        surf.fill((24, 28, 40))
        card = pygame.Rect(10 * S, 10 * S, LOGICAL_W - 20 * S,
                           LOGICAL_H - 34 * S)
        draw_panel(surf, card, COLORS[stars], INK, radius=6 * S)
        x, y = card.x + 10 * S, card.y + 8 * S
        surf.blit(big.render("BADGES" if self.back else "TRAINER CARD",
                             True, INK), (x, y))
        for i in range(stars):
            self._star(surf, card.right - (12 + 11 * i) * S, y + 6 * S)
        body = pygame.Rect(x, card.y + 28 * S, card.width - 20 * S,
                           card.height - 36 * S)
        draw_panel(surf, body, PANEL_DARK, BOX_BORDER, radius=4 * S)
        (self._badges if self.back else self._front)(surf, body, font)
        hint = "A: turn over   B: back"
        surf.blit(font.render(hint, True, FAINT),
                  (card.x + 4 * S, card.bottom + 5 * S))

    def _front(self, surf, body, font) -> None:
        rows = self.rows()
        step = min(18 * S, (body.height - 8 * S) // len(rows))
        right = body.right - 62 * S
        for i, (label, value) in enumerate(rows):
            y = body.y + 6 * S + i * step
            surf.blit(font.render(label, True, FAINT), (body.x + 8 * S, y))
            img = font.render(value, True, INK)
            surf.blit(img, (right - img.get_width(), y))
        img = self.game.assets.player["down"][0]
        k = min(48 * S / img.get_width(), (body.height - 12 * S)
                / img.get_height(), 3)
        img = pygame.transform.scale(
            img, (int(img.get_width() * k), int(img.get_height() * k)))
        surf.blit(img, img.get_rect(center=(body.right - 30 * S,
                                            body.centery)))

    def _badges(self, surf, body, font) -> None:
        names = badge_order(self.game)
        cols = 4
        rows = -(-len(names) // cols)
        cw, ch = body.width // cols, body.height // rows
        size = min(24 * S, ch - 16 * S)
        for i, b in enumerate(names):
            cx = body.x + cw * (i % cols) + cw // 2
            y = body.y + ch * (i // cols) + max(
                2 * S, (ch - size - 14 * S) // 2)
            have = b in self.game.state.badges
            box = pygame.Rect(cx - size // 2, y, size, size)
            img = self._picture(b, size) if have else None
            if img is not None:
                surf.blit(img, img.get_rect(center=box.center))
            else:
                pts = [box.midtop, box.midright, box.midbottom, box.midleft]
                if have:
                    hue = sum(map(ord, b)) * 47 % 360
                    c = pygame.Color(0)
                    c.hsva = (hue, 65, 90, 100)
                    pygame.draw.polygon(surf, c, pts)
                pygame.draw.polygon(surf, INK if have else (70, 80, 100),
                                    pts, S)
            if have:
                text = b.replace("-", " ").replace("_", " ").title()
                while text and font.size(text)[0] > cw - 2 * S:
                    text = text[:-1]
                t = font.render(text, True, INK)
                surf.blit(t, (cx - t.get_width() // 2, box.bottom + 2 * S))

    def _picture(self, badge: str, size: int):
        """`badges/<id>.png` in the game folder, or None."""
        if badge not in self._art:
            a, img = self.game.assets, None
            path = a.sheet_path(a.root, f"badges/{badge}")
            if os.path.isfile(path):
                img = pygame.image.load(path).convert_alpha()
                k = size / max(img.get_size())
                img = pygame.transform.scale(
                    img, (int(img.get_width() * k), int(img.get_height() * k)))
            self._art[badge] = img
        return self._art[badge]

    @staticmethod
    def _star(surf, cx: int, cy: int) -> None:
        r = 5 * S
        for pts in (((0, -r), (S * 2, S), (-S * 2, S)),
                    ((-r, -S), (r, -S), (0, S * 2)),
                    ((-r + 2 * S, r - S), (0, -S * 2), (S * 2, S)),
                    ((r - 2 * S, r - S), (0, -S * 2), (-S * 2, S))):
            pygame.draw.polygon(surf, (255, 222, 92),
                                [(cx + x, cy + y) for x, y in pts])
