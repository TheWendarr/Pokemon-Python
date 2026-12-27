"""Raising creatures: the Day Care, eggs, and the people who teach, recall
and delete moves. Each is a script command that runs a conversation.

`GameState.daycare` holds the (up to two) creatures left there,
`GameState.nursery` the rest: their levels when they came, steps since the
last chance of an egg, and the egg once there is one. The flag
`daycare_egg` is set while an egg waits, for scripts and `visible_if`.
"""
from __future__ import annotations

import pygame

from ..core import breeding
from ..core.experience import exp_total
from ..core.pokemon import MoveSlot
from . import anim
from .config import A, LOGICAL_H, LOGICAL_W, SCALE as S
from .dialog import DialogScene, TEXT, draw_box, wrap_text
from .scene import Scene

EGG_FLAG = "daycare_egg"
FEE = 100                       # to take one back, and again for each level


class Talk(Scene):
    """A conversation written as a generator: it yields the scenes to show,
    one after the other, and is sent each one's result (its `answer`, or
    the option picked in a ChoiceScene)."""
    translucent = True

    def __init__(self, game, talk):
        super().__init__(game)
        self.talk, self.shown = talk, None

    def update(self) -> None:                # only runs once back on top
        from .menus.choice import ChoiceScene
        got = self.game.last_choice if isinstance(self.shown, ChoiceScene) \
            else getattr(self.shown, "answer", None)
        try:
            self.shown = self.talk.send(None if self.shown is None else got)
        except StopIteration:
            self.game.pop()
            return
        self.game.push(self.shown)

    def handle(self, inp) -> None:
        pass

    def draw(self, surf) -> None:
        pass


def say(game, *lines) -> DialogScene:
    return DialogScene(game, list(lines))


def ask(game, prompt, labels=("YES", "NO")):
    from .menus.choice import ChoiceScene
    return ChoiceScene(game, prompt, list(labels))


def pick_mon(game, prompt, refuse=lambda mon: None):
    """The party screen; its answer is the creature picked, or None.
    `refuse(mon)` may give a reason it can't be this one."""
    from .menus.party import PartyScene

    def pick(i):
        mon = game.state.party[i]
        why = "That's an EGG!" if mon.egg else refuse(mon)
        if why:
            return why
        scene.answer = mon
        return None
    scene = PartyScene(game, purpose="item", prompt=prompt, on_pick=pick)
    scene.answer = None
    return scene


def give(game, mon) -> str:
    """Into the party, or a box if it is full. Returns what to say."""
    st = game.state
    if len(st.party) < 6:
        st.party.append(mon)
        return ""
    box, _ = st.pc.append(mon)
    return f"It was sent to {st.pc.boxes[box].name} on the PC."


# ── the Day Care ─────────────────────────────────────────────────────
def stepped(st) -> None:
    """The player took a step: eggs in the party get closer to hatching,
    those at the Day Care learn a little, and now and then there is an egg."""
    warm_eggs(st)
    if not st.daycare:
        return
    for mon in st.daycare:
        if mon.level < 100:
            mon.exp += 1
    n = st.nursery
    if len(st.daycare) < 2 or n.get("egg") is not None:
        return
    n["steps"] = n.get("steps", 0) + 1
    if n["steps"] >= breeding.EGG_CHECK:
        n["steps"] = 0
        chance = breeding.compatibility(*st.daycare)
        if chance and st.rng.randrange(100) < chance:
            n["egg"] = breeding.make_egg(*st.daycare, st.data, st.rng)
            st.flags.add(EGG_FLAG)


def level_now(mon) -> int:
    """The level its EXP is worth; it shows once it is taken back."""
    lv, rate = mon.level, mon.species.growth_rate
    while lv < 100 and mon.exp >= exp_total(rate, lv + 1):
        lv += 1
    return lv


def grow_up(mon, data) -> int:
    """Turn the EXP gained at the Day Care into levels. New moves push out
    the oldest, and nobody evolves. Returns the levels gained."""
    before, now = mon.level, level_now(mon)
    for e in mon.species.learnset.get("level_up", []):
        if before < e.level <= now and data.has_move(e.move) \
                and mon.move_slot(e.move) is None:
            md = data.move(e.move)
            mon.moves = [*mon.moves, MoveSlot(md.id, md.pp, md.pp)][-4:]
    mon.level = now
    mon.bind(data)
    mon.current_hp = mon.max_hp
    return now - before


def get_along(a, b) -> str:
    chance = breeding.compatibility(a, b)
    return ("They play together all day long." if chance >= 70
            else "They get along well." if chance >= 50
            else "They don't mind each other much." if chance
            else "They'd rather play with others than each other.")


def daycare_talk(game):
    st = game.state
    if st.nursery.get("egg") is not None:
        yield say(game, "Oh, it's you! Your POKEMON were holding an EGG. "
                        "We have no idea where it came from!")
        if (yield ask(game, "Will you take the EGG?")) == 0:
            egg = st.nursery.pop("egg")
            st.flags.discard(EGG_FLAG)
            game.audio.play_sfx("confirm")
            yield say(game, "{player} received the EGG!",
                      *filter(None, [give(game, egg)]), "Take good care of it!")
        elif (yield ask(game, "We'll have to keep it then. Is that all "
                              "right?")) == 0:
            st.nursery.pop("egg")
            st.flags.discard(EGG_FLAG)
            return
        else:
            return
    names = " and ".join(m.name for m in st.daycare)
    if names:
        yield say(game, f"We're looking after {names}.",
                  *([get_along(*st.daycare)] if len(st.daycare) == 2 else []))
    else:
        yield say(game, "Welcome to the Day Care! We can raise your POKEMON "
                        "while you travel.")
    while True:
        acts = (["LEAVE ONE"] if len(st.daycare) < 2 else []) \
            + (["TAKE ONE BACK"] if st.daycare else []) + ["GOODBYE"]
        act = acts[(yield ask(game, "What would you like to do?", acts))]
        if act == "LEAVE ONE":
            yield from _leave(game)
        elif act == "TAKE ONE BACK":
            yield from _take(game)
        else:
            yield say(game, "Come again!")
            return


def _leave(game):
    st = game.state

    def refuse(mon):
        if not any(m.current_hp > 0 for m in st.party if m is not mon):
            return "That's your last able POKEMON!"
    mon = yield pick_mon(game, "Leave which POKEMON?", refuse)
    if mon is None:
        return
    st.party[:] = [m for m in st.party if m is not mon]
    st.daycare.append(mon)
    st.nursery.setdefault("levels", []).append(mon.level)
    st.nursery["steps"] = 0
    yield say(game, f"We'll take good care of {mon.name}!")


def _take(game):
    st = game.state
    i = yield ask(game, "Which one do you want back?", [
        f"{m.name} Lv{level_now(m)}" for m in st.daycare] + ["CANCEL"])
    if i >= len(st.daycare):
        return
    mon = st.daycare[i]
    gained = level_now(mon) - st.nursery["levels"][i]
    cost = FEE * (1 + gained)
    grew = f"{mon.name} grew by {gained} level{'s' * (gained != 1)}. " \
        if gained else ""
    if (yield ask(game, f"{grew}That will be ${cost}. OK?")) != 0:
        return
    if len(st.party) >= 6:
        yield say(game, "But your party is full!")
    elif st.money < cost:
        yield say(game, "But you don't have enough money!")
    else:
        st.money -= cost
        grow_up(mon, st.data)
        st.daycare.pop(i)
        st.nursery["levels"].pop(i)
        st.nursery["steps"] = 0
        st.party.append(mon)
        yield say(game, f"{{player}} took {mon.name} back.")


# ── people who know about moves ──────────────────────────────────────
def _fee(game, spec) -> tuple:
    """(what it costs in words, whether the player has it, pay())"""
    st, item = game.state, spec.get("item")
    qty, money = int(spec.get("qty", 1)), int(spec.get("money", 0))
    words = []
    if item:
        it = st.data.item(item)
        words.append(f"{qty} {it.name if it else item}")
    if money:
        words.append(f"${money}")

    def pay():
        st.money -= money
        if item:
            st.bag[item] -= qty
            if st.bag[item] <= 0:
                del st.bag[item]
    return (" and ".join(words), st.money >= money
            and (not item or st.bag.get(item, 0) >= qty), pay)


def _teach(game, mon, move: str):
    """Learn a move, perhaps forgetting another. Sends back whether it did."""
    from .menus.learn import teach
    depth, result = len(game.scenes), []
    teach(game, mon, move, result.append)
    shown = game.scenes[depth:]              # let the talk push it itself
    del game.scenes[depth:]
    yield shown[0]
    return bool(result and result[-1])


def forgotten(mon) -> list[str]:
    """Level-up moves it could know by now but doesn't."""
    return [m for m in mon.species.level_up_moves(mon.level)
            if mon._data.has_move(m) and mon.move_slot(m) is None]


def relearn_talk(game, spec):
    price, able, pay = _fee(game, spec)
    if (yield ask(game, "Shall I help a POKEMON remember a move?"
                  + (f" It costs {price}." if price else ""))) != 0:
        return
    if not able:
        yield say(game, f"You don't have {price}.")
        return
    mon = yield pick_mon(game, "Who should remember a move?", lambda m: None
                         if forgotten(m) else "It has nothing to remember.")
    yield from _choose_and_teach(game, mon, mon and forgotten(mon), pay)


def tutor_talk(game, spec):
    data = game.data
    offered = spec.get("moves") or [spec["move"]]
    names = " or ".join(data.move(m).name for m in offered) \
        if len(offered) < 3 else "a special move"
    price, able, pay = _fee(game, spec)
    if (yield ask(game, f"Shall I teach a POKEMON {names}?"
                  + (f" It costs {price}." if price else ""))) != 0:
        return
    if not able:
        yield say(game, f"You don't have {price}.")
        return

    def fits(mon):
        if spec.get("species"):
            return [m for m in offered if mon.species_id in spec["species"]
                    and mon.move_slot(m) is None]
        ls = mon.species.learnset
        can = {*ls.get("tutor", ()), *ls.get("machine", ())}
        return [m for m in offered if m in can and mon.move_slot(m) is None]
    mon = yield pick_mon(game, "Who should learn it?", lambda m: None
                         if fits(m) else "It can't learn that.")
    yield from _choose_and_teach(game, mon, mon and fits(mon), pay,
                                 spec.get("flag"))


def _choose_and_teach(game, mon, moves, pay, flag=None):
    if mon is None:
        return
    if len(moves) > 1:
        i = yield ask(game, f"Which move for {mon.name}?", [
            game.data.move(m).name for m in moves] + ["CANCEL"])
        if i >= len(moves):
            return
        moves = [moves[i]]
    if (yield from _teach(game, mon, moves[0])):
        pay()
        if flag:
            game.state.flags.add(flag)


def delete_talk(game):
    if (yield ask(game, "Shall I make a POKEMON forget a move?")) != 0:
        return
    mon = yield pick_mon(game, "Who should forget a move?", lambda m: None
                         if len(m.moves) > 1 else "It only knows one move.")
    if mon is None:
        return
    names = [game.data.move(s.move_id).name for s in mon.moves]
    i = yield ask(game, "Which move should be forgotten?", names + ["CANCEL"])
    if i < len(names) and (yield ask(
            game, f"Forget {names[i]} for good?")) == 0:
        del mon.moves[i]
        game.audio.play_sfx("confirm")
        yield say(game, f"{mon.name} forgot {names[i]} completely.")


def command(game, key: str, spec):
    """The conversation a script command starts."""
    spec = spec if isinstance(spec, dict) else {}
    return Talk(game, {"daycare": lambda: daycare_talk(game),
                       "relearn_move": lambda: relearn_talk(game, spec),
                       "teach_move": lambda: tutor_talk(game, spec),
                       "forget_move": lambda: delete_talk(game)}[key]())


# ── eggs ─────────────────────────────────────────────────────────────
def warm_eggs(st) -> None:
    """One step for the eggs in the party. At 1 they are ready."""
    step = breeding.warm_steps(st.party)
    for m in st.party:
        if m.egg:
            m.egg = max(1, m.egg - step)


def hatch_ready(game) -> bool:
    """Start hatching an egg that is ready, if there is one."""
    ripe = next((m for m in game.state.party if m.egg == 1), None)
    if ripe is not None:
        game.push(HatchScene(game, ripe))
    return ripe is not None


def egg_words(mon) -> str:
    left = mon.egg / breeding.CYCLE_STEPS
    return ("Something is moving inside. It must be about to hatch!"
            if left <= 5 else
            "It stirs now and then. It won't be too long." if left <= 10 else
            "What will hatch from this? It still needs some time."
            if left <= 40 else
            "What will hatch from this? It will take a long time yet.")


_SHAPE = ("....oooo....", "...oWWcco...", "..oWWcccco..", "..oWccccco..",
          ".oWccgcccco.", ".occcggccco.", ".occcccccco.", ".ocgcccggco.",
          ".oggcccgcso.", "..occcccso..", "...osssso...", "....oooo....")
_INK = {"o": (72, 64, 56), "W": (255, 255, 255), "c": (250, 240, 214),
        "s": (222, 204, 168), "g": (120, 184, 112)}


def egg_image(game, size: int) -> pygame.Surface:
    """An egg to fit `size` pixels: the game's `egg.png`, or a plain one."""
    cache = game.__dict__.setdefault("_eggs", {})
    if size not in cache:
        if game.fs.exists("egg.png"):
            img = pygame.image.load(game.fs.path("egg.png")).convert_alpha()
        else:
            img = pygame.Surface((12, 12), pygame.SRCALPHA)
            for y, row in enumerate(_SHAPE):
                for x, c in enumerate(row):
                    if c in _INK:
                        img.set_at((x, y), _INK[c])
        k = size / max(img.get_size())
        cache[size] = pygame.transform.scale(
            img, (int(img.get_width() * k), int(img.get_height() * k)))
    return cache[size]


class HatchScene(Scene):
    """The egg rocks faster and faster, bursts into light, and there it is."""
    translucent = False
    ROCK, WHITE, SHOW = 60, 200, 230         # when each part begins

    def __init__(self, game, mon):
        super().__init__(game)
        self.mon, self.t, self.done = mon, 0, False
        self.egg = egg_image(game, 48 * S)
        self._load_sprite()
        game.audio.play_music("evolution", loop=False)

    def _load_sprite(self) -> None:
        sp = self.mon.species
        self.sprite = self.game.assets.battler_fit(
            self.mon.species_id, sp.name, (120 * S, 110 * S), dex=sp.dex)

    def update(self) -> None:
        self.t += 1
        self._load_sprite()             # a download may arrive on the way
        if self.t == self.SHOW:
            breeding.hatch(self.mon)
            self.mon.met = {"place": self.game.place_name(), "level": 1}
            self.game.state.register_caught(self.mon.species_id)
            self.game.audio.play_cry(self.mon.species.dex)
            self.game.audio.play_sfx("evo_done")

    def handle(self, inp) -> None:
        if A in inp.pressed and self.t > self.SHOW + 30 and not self.done:
            self.done = True
            self.game.pop()
            self.game.push(Talk(self.game, name_talk(self.game, self.mon)))

    def draw(self, surf) -> None:
        t = self.t
        surf.fill((24, 32, 56))
        floor = LOGICAL_H - 60 * S
        cx = LOGICAL_W // 2
        if t < self.SHOW:
            img, tilt = self.egg, 0
            if t >= self.ROCK:
                k = (t - self.ROCK) / (self.WHITE - self.ROCK)
                beat = max(6, int(28 - 20 * k))
                tilt = (0, 9, 0, -9)[(t // max(1, beat // 4)) % 4]
            img = pygame.transform.rotate(img, tilt) if tilt else img
            surf.blit(img, img.get_rect(midbottom=(cx, floor)))
            if t >= self.WHITE:
                self._wash(surf, anim.ease_in(
                    (t - self.WHITE) / (self.SHOW - self.WHITE)))
            self._text(surf, "Oh? The EGG is moving!")
        else:
            surf.blit(self.sprite, self.sprite.get_rect(midbottom=(cx, floor)))
            self._wash(surf, 1 - min(1, (t - self.SHOW) / 30))
            self._text(surf, f"{self.mon.species.name} hatched from the EGG!")

    @staticmethod
    def _wash(surf, k: float) -> None:
        if k > 0:
            w = pygame.Surface(surf.get_size())
            w.fill((255, 255, 255))
            w.set_alpha(int(255 * k))
            surf.blit(w, (0, 0))

    def _text(self, surf, text: str) -> None:
        font = self.game.assets.font
        rect = pygame.Rect(4 * S, LOGICAL_H - 52 * S, LOGICAL_W - 8 * S, 48 * S)
        draw_box(surf, rect)
        for i, ln in enumerate(wrap_text(font, text, rect.width - 16 * S)[:3]):
            surf.blit(font.render(ln, True, TEXT),
                      (rect.x + 8 * S, rect.y + 7 * S + i * 14 * S))


def name_talk(game, mon):
    from .menus.naming import NameEntryScene
    name = mon.species.name
    if (yield ask(game, f"Give a nickname to the new {name}?")) == 0:
        yield NameEntryScene(
            game, f"{name}'s nickname?",
            lambda n: setattr(mon, "nickname", n if n != name else None),
            default=name)
