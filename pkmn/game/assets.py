"""Asset loading: overworld art is procedural (tools/make_assets.py),
while species *battlers* are real Gen 5 sprites fetched and cached by
pkmn/game/sprites.py, with the original hashed-hue blob as an offline
fallback. The repository itself still ships no third-party assets — the
sprite cache is populated on demand (or via `python -m pkmn.cli.sprites`).
"""
from __future__ import annotations

import os

import pygame

from . import sprites
from .config import ASSET_DIR, BASE_TILE, SCALE, SPRITE_PX, TILE
from .pixelfont import PixelFont


class Assets:
    def __init__(self, root: str = ASSET_DIR, font: str | None = None):
        self.root = root
        self.player, self.player_h = self._char_sheet(
            os.path.join(root, "player.png"))
        self._default_player = (self.player, self.player_h)
        self.player_sprite = ""
        self.npc, self.npc_h = self._char_sheet(os.path.join(root, "npc.png"))
        self._sheets: dict[str, tuple] = {}
        self._portraits: dict[str, pygame.Surface | None] = {}
        self.font, self.font_big = self._load_fonts(root, font)
        self._battlers: dict[tuple, pygame.Surface] = {}
        self._icons: dict[tuple, pygame.Surface] = {}
        self._fitted: dict[tuple, pygame.Surface] = {}
        self._real: set = set()
        self._missing: set = set()     # (dex, back) with no sprite on hand

    @staticmethod
    def _load_fonts(root: str, font: str | None) -> tuple:
        """(body, heading) fonts. Default: the built-in pixel font on the
        art's pixel grid (SCALE) and one step larger. A game may name its
        own TTF/OTF with settings.font; a bad path falls back quietly."""
        if font:
            path = os.path.join(root, font)
            try:
                return (pygame.font.Font(path, 14 * SCALE),
                        pygame.font.Font(path, 18 * SCALE))
            except (OSError, pygame.error, FileNotFoundError):
                pass
        return PixelFont(SCALE), PixelFont(SCALE + 1)

    @staticmethod
    def sheet_path(root: str, sprite: str) -> str:
        """Resolve an object's `sprite` property to a file in the game
        folder: "npc-guard" -> <root>/npc-guard.png. Paths may include
        sub-folders; a missing extension defaults to .png."""
        name = sprite if os.path.splitext(sprite)[1] else sprite + ".png"
        return os.path.join(root, name)

    def use_player(self, sprite: str = "") -> None:
        """Draw the player with a named sheet from the game folder ("" or
        a missing file -> the game's player.png)."""
        if sprite == self.player_sprite:
            return
        self.player_sprite = sprite
        if not sprite:
            self.player, self.player_h = self._default_player
            return
        try:
            self.player, self.player_h = self._char_sheet(
                self.sheet_path(self.root, sprite))
        except (pygame.error, FileNotFoundError):
            self.player, self.player_h = self._default_player

    def cycling(self) -> tuple | None:
        """The player's cycling sheet: `player-bike.png`, or `<sheet>-bike`
        beside a sheet chosen with set_player. None if there isn't one."""
        name = f"{self.player_sprite or 'player'}-bike"
        if name not in self._sheets:
            try:
                self._sheets[name] = self._char_sheet(
                    self.sheet_path(self.root, name))
            except (pygame.error, FileNotFoundError):
                self._sheets[name] = None
        return self._sheets[name]

    def character(self, sprite: str = "") -> tuple:
        """(frames by facing, frame height) for a named NPC sheet.

        "" uses the default npc.png. Sheets load once and are cached; a
        missing or unreadable file falls back to npc.png rather than
        crashing (pkmn-lint reports it as an error)."""
        if not sprite:
            return self.npc, self.npc_h
        if sprite not in self._sheets:
            try:
                self._sheets[sprite] = self._char_sheet(
                    self.sheet_path(self.root, sprite))
            except (pygame.error, FileNotFoundError):
                self._sheets[sprite] = (self.npc, self.npc_h)
        return self._sheets[sprite]

    def trainer_portrait(self, name: str | None) -> pygame.Surface | None:
        """Battle art for a trainer, or None if the game has none.

        `name` is a path in the game folder ("trainers/john.png") or a
        sprite name: "npc-john" looks for trainers/npc-john.png, then
        trainers/john.png. Art is drawn on the 1x grid and scaled up
        to the canvas (SCALE), like the walk sheets."""
        return self._trainer_art(name)

    def trainer_banner(self, name: str | None) -> pygame.Surface | None:
        """The banner behind a trainer's large battle art, or None: a
        second picture named like the portrait plus "-banner"
        (trainers/john.png, trainers/john-banner.png), 256 wide on the 1x
        grid and usually 48 tall, a quarter of the screen."""
        return self._trainer_art(name, "-banner")

    def _trainer_art(self, name, suffix: str = ""):
        if not name:
            return None
        key = name + suffix
        if key in self._portraits:
            return self._portraits[key]
        base = name[4:] if name.startswith("npc-") else name
        stem, ext = os.path.splitext(name)
        tries = ([stem + suffix + ext] if "/" in name or ext
                 else [f"trainers/{name}{suffix}", f"trainers/{base}{suffix}"])
        surf = None
        for t in tries:
            path = self.sheet_path(self.root, t)
            if os.path.isfile(path):
                try:
                    img = pygame.image.load(path).convert_alpha()
                except pygame.error:
                    continue
                w, h = img.get_size()
                surf = pygame.transform.scale(img, (w * SCALE, h * SCALE))
                break
        self._portraits[key] = surf
        return surf

    @staticmethod
    def _char_sheet(path):
        """Load a character sheet -> ({facing: [frames]}, frame_height).

        Sheets are authored on the BASE_TILE grid (16px cells): a grid of
        4 rows (down, up, left, right) x N walk frames, each cell 16 wide
        x (height/4) tall. A square sheet taller than 4 tiles holds 4x4
        square cells instead (128x128 -> 32x32 frames, the Gen 4/5
        overworld size); those draw centred on the tile, feet on its
        bottom edge. Frames are upscaled to the render TILE size at load
        (nearest, crisp). The legacy 64x16 single-frame strip is still
        accepted."""
        sheet = pygame.image.load(path).convert_alpha()
        w, h = sheet.get_size()
        facings = ("down", "up", "left", "right")
        bt = BASE_TILE
        scale = pygame.transform.scale
        if h == bt and w == 4 * bt:                       # legacy strip
            return ({f: [scale(sheet.subsurface((i * bt, 0, bt, bt)),
                               (TILE, TILE))]
                     for i, f in enumerate(facings)}, TILE)
        cols, fh = w // bt, h // 4                        # animated grid
        fw = bt
        if w == h and fh > bt:                            # square cells
            fw, cols = fh, 4
        return ({f: [scale(sheet.subsurface((c * fw, r * fh, fw, fh)),
                           (fw * SCALE, fh * SCALE))
                     for c in range(cols)]
                 for r, f in enumerate(facings)}, fh * SCALE)

    def battler(self, species_id: str, name: str, *, dex: int | None = None,
                back: bool = False, wait: bool = True) -> pygame.Surface:
        """Real Gen 5 sprite (front, or back for the player's side),
        cached in memory and on disk. Falls back to a hashed-hue blob
        when the sprite isn't available (offline, or no dex given).

        A sprite that has to be downloaded first may come later: ask again
        each time it is drawn and the blob gives way to it. `wait` holds the
        game a moment for it, so that mostly no blob is seen at all."""
        key = (species_id, back)
        hit = self._battlers.get(key)
        # A placeholder cached by a caller that had no dex (the save
        # list) must not stick: look for the real sprite once a dex comes.
        if hit is not None and (key in self._real or not dex
                                or (dex, back) in self._missing):
            return hit
        surf = self._real_sprite(dex, back, wait) if dex else None
        if surf is None:
            if dex and not sprites.coming(dex, back=back):
                self._missing.add((dex, back))   # don't look every frame
            surf = hit or self._placeholder(species_id, name)
        else:
            self._real.add(key)
        self._battlers[key] = surf
        return surf

    def coming(self, species_id: str, *, dex: int | None,
               back: bool = False) -> bool:
        """Whether `battler` gives a blob only for now, because the sprite
        is still being downloaded."""
        return ((species_id, back) not in self._real
                and sprites.coming(dex, back=back))

    def battler_fit(self, species_id: str, name: str, box: tuple, *,
                    dex: int | None = None,
                    back: bool = False) -> pygame.Surface:
        """The battler cropped to its visible pixels and scaled to sit on
        the canvas's pixel grid: a real Gen 5 sprite pixel becomes SCALE
        screen pixels (the DS's 1:1 size on this 256x192 canvas), stepping
        down in half-steps only when the creature would overflow `box`
        (w, h). Placeholders keep their drawn size."""
        src = self.battler(species_id, name, dex=dex, back=back)
        key = (species_id, back, tuple(box), (species_id, back) in self._real)
        hit = self._fitted.get(key)
        if hit is not None:
            return hit
        crop_r = src.get_bounding_rect(min_alpha=1)
        if crop_r.width == 0 or crop_r.height == 0:
            crop_r = src.get_rect()
        crop = src.subsurface(crop_r)
        fit = min(box[0] / crop_r.width, box[1] / crop_r.height)
        if (species_id, back) in self._real:
            # the cached image is 2x native, so half-steps stay crisp
            k = min(SCALE / 2, max(0.5, int(fit * 2) / 2))
            out = pygame.transform.scale(
                crop, (int(crop_r.width * k), int(crop_r.height * k)))
        else:
            k = min(1.0, fit)
            out = crop if k == 1.0 else pygame.transform.smoothscale(
                crop, (int(crop_r.width * k), int(crop_r.height * k)))
        self._fitted[key] = out
        return out

    def icon(self, species_id: str, name: str, size: int, *,
             dex: int | None = None) -> pygame.Surface:
        """The front battler cropped to its visible pixels and scaled to
        fit a `size` x `size` box (crisp nearest scaling), for menus. They
        show many at once, so none of them is waited for."""
        src = self.battler(species_id, name, dex=dex, wait=False)
        key = (species_id, size, (species_id, False) in self._real)
        hit = self._icons.get(key)
        if hit is not None:
            return hit
        box = src.get_bounding_rect(min_alpha=1)
        if box.width == 0 or box.height == 0:
            box = src.get_rect()
        crop = src.subsurface(box)
        k = size / max(box.width, box.height)
        out = pygame.transform.scale(
            crop, (max(1, int(box.width * k)), max(1, int(box.height * k))))
        self._icons[key] = out
        return out

    @staticmethod
    def _real_sprite(dex: int, back: bool, wait: bool = True):
        path = sprites.sprite_path(dex, back=back, timeout=None if wait else 0)
        if not path:
            return None
        try:
            img = pygame.image.load(path).convert_alpha()
        except Exception:
            sprites.discard(dex, back=back)      # damaged: download it again
            return None
        w = img.get_width()
        if w != SPRITE_PX:
            if SPRITE_PX > w and SPRITE_PX % w == 0:
                # crisp integer upscale (e.g. 96 -> 192); no detail lost
                img = pygame.transform.scale(img, (SPRITE_PX, SPRITE_PX))
            else:
                img = pygame.transform.smoothscale(img, (SPRITE_PX, SPRITE_PX))
        return img

    @staticmethod
    def _placeholder(species_id: str, name: str) -> pygame.Surface:
        h = sum(ord(c) * (i + 7) for i, c in enumerate(species_id))
        color = pygame.Color(0)
        color.hsva = (h % 360, 65, 85, 100)
        dark = pygame.Color(0)
        dark.hsva = (h % 360, 70, 50, 100)
        s = pygame.Surface((SPRITE_PX, SPRITE_PX), pygame.SRCALPHA)
        pygame.draw.circle(s, dark, (96, 104), 84)
        pygame.draw.circle(s, color, (96, 104), 72)
        pygame.draw.circle(s, (255, 255, 255), (68, 80), 16)
        pygame.draw.circle(s, (255, 255, 255), (120, 80), 16)
        pygame.draw.circle(s, (20, 20, 30), (72, 84), 8)
        pygame.draw.circle(s, (20, 20, 30), (124, 84), 8)
        letter = PixelFont(SCALE * 2).render(
            name[:1], True, (255, 255, 255))
        s.blit(letter, letter.get_rect(center=(96, 144)))
        return s
