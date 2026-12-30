"""Evolution cutscene pushed on top of the scene stack after a battle win
(docs/ANIMATIONS.md 1.13). It lasts as long as the `evolution` song: the
new shape comes out of the white on the song's last chord (`reveal`), and
the sparkles stop when that chord does (`end`). anim.evo_times finds both,
from the game's `evolution_cues` or the song's length. One clock, which
follows the music, runs through the phases:

  text1    0-60       "What? {name} is evolving!"; light motes drift in
                      (A skips ahead to the flicker)
  flash    60 to      colour / white flicker that speeds up, from as slow
           reveal-30  as 30 f in a long song to 12 f and then 2 f in the
                      last 180; in its last third the white shape
                      alternates old/new. B cancels.
  whiteout to reveal  the screen floods white (ease in)
  emerge   40 f       the new sprite fades in from white; a ring bursts
  text2    from there sparkles, the new cry, "Congratulations! ...";
                      A leaves from `end` on, or at once if cancelled
  done     pops self off the scene stack
"""
from __future__ import annotations

import pygame

from ..core import evolution
from ..core.pokemon import PokemonState, evolve, moves_due
import math

from . import anim
from .config import A, B, FPS, LOGICAL_H, LOGICAL_W, SCALE as S
from .dialog import BOX_BORDER, TEXT, draw_box, wrap_chunks
from .scene import Scene

EVO_BOX = (120 * S, 110 * S)    # most room the evolving creature may take
_WHITE_DUR   = anim.EVO_WHITE - anim.EVO_FLICKER   # the white flood
_EMERGE_DUR  = anim.EVO_EMERGE - anim.EVO_WHITE    # the new sprite appears
_TEXT_UNTIL  = 160                                 # "What? ..." stays up
_SONG        = "evolution"

_BG = (8, 12, 24)   # same dark-navy used by the battle backdrop


def _white_surface(surf: pygame.Surface) -> pygame.Surface:
    """Return a white-filled copy, preserving per-pixel alpha."""
    white = surf.copy()
    white.fill((255, 255, 255), special_flags=pygame.BLEND_RGB_MAX)
    return white


def left_behind(mon, shell: str, data) -> PokemonState:
    """The shell of a creature that evolved: the same creature otherwise."""
    d = mon.to_dict()
    species = data.species(shell)
    d.update(species=shell, nickname=None, held_item=None, status=None,
             current_hp=-1, gender="genderless", ball="poke-ball",
             ability=species.abilities[0] if species.abilities else "")
    return PokemonState.from_dict(d, data)


class EvolutionScene(Scene):
    def __init__(self, game, state, target_species: str, *,
                 can_cancel: bool = True):
        super().__init__(game)
        self._can_cancel = can_cancel          # a stone or trade can't be stopped
        self._state  = state
        self._target = target_species
        self._old_name = state.nickname or state.species_id.replace("-", " ").title()

        # Pre-load both sprites now so there's no hitch mid-animation.
        self._old_id = state.species_id
        self._new_dex = getattr(game.data.species(target_species),
                                "dex", None) or 0
        self._old_sprite = self._new_sprite = None
        self._load_sprites()

        # when the new shape is there and when it is all over, in frames
        cues = game.setting("evolution_cues", None)
        self.reveal, self.end = anim.evo_times(
            cues, None if cues else game.audio.song_length(_SONG))
        self.flood = self.reveal - _WHITE_DUR
        self.clock = 0                  # frames since the cutscene began

        self._phase     = "text1"
        self._since     = 0             # the clock when this phase began
        self._playing   = False
        self._cancelled = False
        self._evolved   = False
        self._new_name  = ""

    def _load_sprites(self) -> None:
        """Both sprites and their white shapes. Asked for every frame, since
        one that is still being downloaded can arrive on the way."""
        fit, data = self.game.assets.battler_fit, self.game.data
        old = fit(self._old_id, self._old_name, EVO_BOX,
                  dex=getattr(data.species(self._old_id), "dex", None))
        new = fit(self._target, self._target.replace("-", " ").title(),
                  EVO_BOX, dex=self._new_dex or None)
        if old is not self._old_sprite:
            self._old_sprite, self._white_old = old, _white_surface(old)
        if new is not self._new_sprite:
            self._new_sprite, self._white_new = new, _white_surface(new)

    # ── input ────────────────────────────────────────────────────────

    def handle(self, inp) -> None:
        if self._phase == "text1" and A in inp.pressed:
            self._go("flash")                     # skip the motes
        elif self._phase == "flash" and B in inp.pressed and self._can_cancel:
            self._cancelled = True
            self.game.audio.fade_music(0.5)
            self._go("text2")
        elif self._phase == "text2" and A in inp.pressed and self.over:
            self._go("done")

    # ── update ───────────────────────────────────────────────────────

    @property
    def over(self) -> bool:
        """The song has resolved, or the player stopped it."""
        return self._cancelled or self.clock >= self.end

    def _advance(self) -> None:
        """One frame on. With a player there, the clock goes by the music,
        so that a slow computer doesn't fall behind it."""
        audio = self.game.audio
        if not self._playing:           # two may wait for their turn at once,
            self._playing = True        # so the song starts with the first frame
            audio.play_music(_SONG, loop=False, restart=True)
        if self.game.headless or self._cancelled:
            self.clock += 1
        elif not audio.is_pending(_SONG):       # else wait for it to begin
            at = audio.music_time(_SONG)
            self.clock = self.clock + 1 if at is None \
                else max(self.clock, round(at * FPS))

    def update(self) -> None:
        self._advance()
        self._load_sprites()
        if self._phase == "text1" and self.clock >= anim.EVO_MOTES:
            self._go("flash", anim.EVO_MOTES)
        if self._phase == "flash" and self.clock >= self.flood:
            self._go("whiteout", self.flood)
        if self._phase == "whiteout" and self.clock >= self.reveal:
            self._commit_evolve()
            self._go("emerge", self.reveal)
        if self._phase == "emerge" and self._timer >= _EMERGE_DUR:
            self._go("text2", self.reveal + _EMERGE_DUR)
        if self._phase == "done":
            self.game.pop()
            if self._evolved:
                self._learn_new_moves()

    def _commit_evolve(self) -> None:
        if self._evolved or self._cancelled:
            return
        st, mon = self.game.state, self._state
        shell = evolution.shed(mon)
        evolve(mon, self.game.data, self._target)
        st.register_caught(mon.species_id)
        # Nincada leaves its shell behind if there is a ball to keep it in
        if shell and len(st.party) < 6 and st.bag.get("poke-ball", 0) > 0:
            st.bag["poke-ball"] -= 1
            st.party.append(left_behind(mon, shell, self.game.data))
            st.register_caught(shell)
        self._evolved  = True
        self._new_name = (self._state.nickname
                          or self._state.species_id.replace("-", " ").title())

    def _learn_new_moves(self) -> None:
        """Moves the new species learns at this very level."""
        from .menus.learn import teach
        mon, data = self._state, self.game.data
        due = moves_due(mon, data)

        def ask(_=None):
            if due:
                teach(self.game, mon, due.pop(0), ask, ask=True)
        ask()

    def _go(self, phase: str, at: int | None = None) -> None:
        """On to `phase`, which begins (or began) at frame `at`."""
        self._phase = phase
        self._since = self.clock if at is None else at
        if phase == "text2" and self._evolved:        # celebrate
            self.game.audio.play_cry(self._new_dex)
            # the chime is in the key of the built-in song; a game that
            # gives cues has a song of its own that ends its own way
            if not self.game.setting("evolution_cues", None):
                self.game.audio.play_sfx("evo_done")

    @property
    def _timer(self) -> int:
        """Frames since this phase began."""
        return self.clock - self._since

    # ── draw ─────────────────────────────────────────────────────────

    def draw(self, surf) -> None:
        c = self.clock
        if self._phase in ("text1", "flash"):
            surf.fill(_BG)
            white, new = (False, False) if self._phase == "text1" \
                else anim.evo_flicker(c, self._since, self.flood)
            sp = (self._white_new if new else self._white_old) if white \
                else self._old_sprite
            surf.blit(sp, self._at(sp))
            self._draw_motes(surf, c)
            if self._phase == "flash" and self._can_cancel:
                hint = self.game.assets.font.render("(B) Cancel", True,
                                                    (140, 140, 140))
                surf.blit(hint, (LOGICAL_W - hint.get_width() - 8 * S, 8 * S))
            if c < max(_TEXT_UNTIL, self.reveal * 2 // 5):
                self._draw_dialog(surf, f"What? {self._old_name} is evolving!")

        elif self._phase == "whiteout":
            k = anim.ease_in(self._timer / _WHITE_DUR)
            bg = tuple(int(c + (255 - c) * k) for c in _BG)
            surf.fill(bg)
            sp = self._white_old
            surf.blit(sp, self._at(sp))

        elif self._phase == "emerge":
            k = anim.ease_out(self._timer / _EMERGE_DUR)
            surf.fill(tuple(int(255 + (c - 255) * k) for c in _BG))
            surf.blit(self._white_new, self._at(self._new_sprite))
            sp = self._new_sprite.copy()
            sp.set_alpha(int(255 * k))
            surf.blit(sp, self._at(sp))
            self._draw_ring(surf, self._timer)

        else:                                   # text2, done
            surf.fill(_BG)
            if self._cancelled:
                surf.blit(self._old_sprite, self._at(self._old_sprite))
                self._draw_dialog(surf, f"{self._old_name} did not evolve.")
            else:
                surf.blit(self._new_sprite, self._at(self._new_sprite))
                self._draw_sparkles(surf, self._timer)
                self._draw_dialog(
                    surf,
                    f"Congratulations! {self._old_name} evolved "
                    f"into {self._new_name}!", more=self.over)

    def _centre(self, sprite) -> tuple:
        x, y = self._at(sprite)
        w, h = sprite.get_size()
        return x + w // 2, y + h // 2

    def _draw_motes(self, surf, c) -> None:
        cx, cy = self._centre(self._old_sprite)
        reach = max(LOGICAL_W, LOGICAL_H) * 0.6
        if self._phase == "flash" and self._since < anim.EVO_MOTES:
            return                              # skipped
        for a, d in anim.evo_motes(c, end=self.flood):
            x = cx + math.cos(a) * reach * d
            y = cy + math.sin(a) * reach * d * 0.7
            pygame.draw.rect(surf, (255, 248, 210),
                             (int(x) // S * S, int(y) // S * S, 2 * S, 2 * S))

    def _draw_ring(self, surf, t) -> None:
        r = anim.ring(t)
        if not r:
            return
        rad, width, alpha = r
        cx, cy = self._centre(self._new_sprite)
        size = (rad + width + 2) * S * 2
        layer = pygame.Surface((size, size), pygame.SRCALPHA)
        pygame.draw.circle(layer, (255, 236, 160, alpha), (size // 2, size // 2),
                           rad * S, width * S)
        surf.blit(layer, (cx - size // 2, cy - size // 2))

    def _draw_sparkles(self, surf, t) -> None:
        """Six stars around it, wave after wave until the song is over."""
        from .battle_fx import _star
        wave, t = divmod(t, anim.EVO_WAVE)
        if wave and self.clock - t + anim.EVO_WAVE > self.end:
            return
        cx, cy = self._centre(self._new_sprite)
        w, h = self._new_sprite.get_size()
        for i in range(6):
            arm = anim.sparkle(t - i * 4)
            if arm:
                a = 2 * math.pi * i / 6 + 0.4 + wave * 0.5
                _star(surf, (255, 250, 200), cx + math.cos(a) * w * 0.55,
                      cy + math.sin(a) * h * 0.5, arm)

    @staticmethod
    def _at(sprite) -> tuple:
        """Top-left that stands `sprite` centred above the dialog box."""
        w, h = sprite.get_size()
        return (LOGICAL_W // 2 - w // 2, LOGICAL_H - 60 * S - h)

    def _draw_dialog(self, surf, text: str, more: bool = True) -> None:
        font = self.game.assets.font
        rect = pygame.Rect(4 * S, LOGICAL_H - 52 * S, LOGICAL_W - 8 * S, 48 * S)
        draw_box(surf, rect)
        pages = wrap_chunks(font, text, rect.width - 16 * S)
        lines = pages[0] if pages else [text]
        for i, ln in enumerate(lines[:3]):
            surf.blit(font.render(ln, True, TEXT),
                      (rect.x + 8 * S, rect.y + 7 * S + i * 14 * S))
        if more:                                # A goes on from here
            surf.blit(font.render("v", True, BOX_BORDER),
                      (rect.right - 14 * S, rect.bottom - 14 * S))
