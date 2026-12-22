"""The phone: people the player can call, and who call the player.

`phone.json` in the game folder names them:

    {"joe": {"name": "Camper Joe", "map": "route_3", "trainer": "beat_joe",
             "chat": ["Hot today!|My tent is an oven."],
             "calls": ["I saw a {swarm}!"],
             "rematch": "Come back to Route 3. I've trained!",
             "rematch_time": "morning,day"},
     "prof": {"name": "Prof. Elm", "script": "call_prof"}}

`chat` is what they say when called, `calls` when they ring; `script` runs
instead of the chat. `trainer` is the flag of a trainer object on `map` with
a `rematch`: when called at `rematch_time` they may ask for one, once a day.
A trainer object with `phone` offers to swap numbers after losing.
"""
from __future__ import annotations

RING_STEPS = (350, 800)         # steps between two calls from anyone
RING_REMATCH = 0.4              # a call asks for a rematch, if one is due
DIAL_REMATCH = 0.5              # a trainer called at any hour wants one
CONTACT_KEYS = {"name", "map", "trainer", "chat", "calls", "script",
                "rematch", "rematch_time"}


class Phone:
    def __init__(self, ow):
        self.ow = ow
        self.game = ow.game
        self.book = ow.game.fs.read_json("phone.json")

    @property
    def st(self):
        return self.game.state

    # ── the address book ─────────────────────────────────────────────
    def contacts(self) -> list[tuple]:
        """[(id, entry)] of everyone whose number the player has."""
        return [(c, self.book[c]) for c in self.st.phone.get("contacts", [])
                if c in self.book]

    def knows(self, cid: str) -> bool:
        return cid in self.st.phone.get("contacts", [])

    def add(self, cid: str) -> None:
        if cid in self.book and not self.knows(cid):
            self.st.phone.setdefault("contacts", []).append(cid)

    def remove(self, cid: str) -> None:
        if self.knows(cid):
            self.st.phone["contacts"].remove(cid)

    def offer(self, cid: str) -> list:
        """Script steps for a trainer who would like to swap numbers."""
        if not self.game.feature("phone", False) or cid not in self.book \
                or self.knows(cid):
            return []
        name = self.book[cid].get("name", cid)
        return [{"choice": {
            "prompt": f"{name} wants to swap phone numbers. OK?",
            "options": [
                {"label": "YES", "then": [
                    {"phone": {"add": cid}},
                    {"say": f"{name}'s number was added to the phone."}]},
                {"label": "NO", "then": []}]}}]

    def place(self, c: dict) -> str:
        tm = self.ow.world._try(c.get("map", ""))
        props = tm.props if tm else {}
        return str(props.get("place") or props.get("fly_name")
                   or c.get("map", "").replace("_", " ").title())

    # ── rematches ────────────────────────────────────────────────────
    def _trainer(self, c: dict):
        tm = self.ow.world._try(c["map"]) if c.get("map") else None
        return next((t for t in (tm.trainers if tm else ())
                     if t.flag == c.get("trainer")), None)

    def _waiting(self, c: dict) -> bool:
        return c.get("trainer") in self.ow.rematches.ready

    def _may_ask(self, cid: str, c: dict) -> bool:
        t = self._trainer(c)
        if t is None or self._waiting(c) \
                or not self.ow.rematches.can_ask(t) \
                or self.st.phone.get("asked", {}).get(cid) == self.game.today():
            return False
        when = c.get("rematch_time")
        return not when or self.game.time_phase() in {
            p.strip() for p in when.split(",")}

    def _ask(self, cid: str, c: dict) -> str:
        self.ow.rematches.ask(c["trainer"])
        self.st.phone.setdefault("asked", {})[cid] = self.game.today()
        return c.get("rematch") or \
            f"Let's battle again! I'm waiting at {self.place(c)}."

    # ── calls ────────────────────────────────────────────────────────
    def talk(self, c: dict, text: str, ring: str) -> None:
        from .dialog import DialogScene
        self.game.audio.play_sfx("menu_select")
        lines = str(text).split("|")
        self.game.push(DialogScene(self.game, [
            ring, f"{c.get('name', '?')}: {lines[0]}", *lines[1:], "Click!"]))

    def dial(self, cid: str) -> None:
        """The player calls someone, from the phone's list."""
        c = self.book[cid]
        if c.get("script") in self.ow.scripts:
            while self.game.top is not self.ow:
                self.game.pop()
            self.ow.start_script(self.ow.scripts[c["script"]],
                                 event_key=f"phone:{cid}")
            return
        if self._waiting(c):
            text = f"I'm waiting for you at {self.place(c)}!"
        elif self._may_ask(cid, c) and (
                c.get("rematch_time")
                or self.st.rng.random() < DIAL_REMATCH):
            text = self._ask(cid, c)
        else:
            text = self.st.rng.choice(c.get("chat") or ["Hello! Take care!"])
        self.talk(c, text, "Ring... Ring...")

    def ring(self, cid: str, text: str) -> None:
        """Someone calls the player, with something to say."""
        self.talk(self.book.get(cid, {"name": cid}), text,
                  "Your phone is ringing!")

    def stepped(self) -> bool:
        """The player took a step. True: the phone rang."""
        st = self.st
        if not self.game.feature("phone", False):
            return False
        able = [(i, c) for i, c in self.contacts()
                if c.get("calls") or c.get("trainer")]
        if not able:
            return False
        due = st.phone.get("next")
        if due is None or st.steps < due:
            if due is None:
                st.phone["next"] = st.steps + st.rng.randint(*RING_STEPS)
            return False
        st.phone["next"] = st.steps + st.rng.randint(*RING_STEPS)
        cid, c = st.rng.choice(able)
        if self._may_ask(cid, c) and (not c.get("calls")
                                      or st.rng.random() < RING_REMATCH):
            text = self._ask(cid, c)
        elif c.get("calls"):
            text = st.rng.choice(c["calls"])
        else:
            return False
        self.ring(cid, text)
        return True
