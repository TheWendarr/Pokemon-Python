"""Talking to a berry plot: planting, watering, mulching and picking."""
from __future__ import annotations

from ..core import berries
from .dialog import DialogScene
from .menus.choice import ask

WATER_CANS = ("sprayduck", "wailmer-pail", "squirt-bottle")
SEEN = ("A {b} was planted here.", "The {b} has sprouted.",
        "This {b} plant is growing taller.", "These {b} flowers are blooming.")


def _use_up(st, item: str) -> None:
    st.bag[item] -= 1
    if st.bag[item] <= 0:
        del st.bag[item]


def tend(ow, spot) -> None:
    game, st, data = ow.game, ow.game.state, ow.game.state.data
    now = game.now()
    plot, state = dict(spot.plot(ow)), spot.grown(ow)

    def say(*lines, then=None):
        game.push(DialogScene(game, list(lines), on_close=then))

    if state is None:
        _tend_empty(ow, spot, plot.get("mulch", "") if not plot.get("berry")
                    else "", say)
        return
    berry = plot["berry"]
    name = data.item(berry).name
    if state.stage == berries.RIPE:
        n = state.yields

        def pick(i):
            if i != 0:
                return
            st.plots[spot.key] = {}
            ow.receive(berry, n, found="{player} picked {what}!")
        ask(game, f"There are {n} {name.replace('Berry', 'Berries')} here. "
                  "Pick them?", ["YES", "NO"], pick)
        return
    line = SEEN[state.stage].format(b=name)
    if not any(st.bag.get(w, 0) > 0 for w in WATER_CANS):
        say(line, *(["The soil is very dry."] if state.dry else []))
        return

    def pour(i):
        if i == 0:
            berries.water(plot, data.berry(berry), now)
            st.plots[spot.key] = plot
            game.audio.play_sfx("splash")
            say(f"{{player}} watered the {name}.", "The plant seems delighted!")
    ask(game, line + " Water it?", ["YES", "NO"], pour)


def _tend_empty(ow, spot, mulch: str, say) -> None:
    game, st, data = ow.game, ow.game.state, ow.game.state.data
    held = [b for b in data.berry_ids() if st.bag.get(b, 0) > 0]
    mulches = [m for m in berries.MULCH if st.bag.get(m, 0) > 0 and not mulch]
    soil = ("The soil is covered in mulch." if mulch
            else "It's soft, loamy soil.")
    if not held and not mulches:
        say(soil)
        return
    acts = (["PLANT"] if held else []) + (["MULCH"] if mulches else [])

    def choose(kind, ids, then):
        names = [data.item(i).name for i in ids]
        ask(game, f"Which {kind}?", names + ["CANCEL"],
            lambda i: then(ids[i]) if i < len(ids) else None)

    def plant(berry):
        _use_up(st, berry)
        st.plots[spot.key] = berries.plant(berry, game.now(), mulch)
        game.audio.play_sfx("confirm")
        say(f"{{player}} planted one {data.item(berry).name} in the soft, "
            "loamy soil.")

    def spread(item):
        _use_up(st, item)
        st.plots[spot.key] = {"berry": "", "mulch": item}
        say(f"The {data.item(item).name} was spread over the soil.")

    def act(i):
        if i < len(acts):
            if acts[i] == "PLANT":
                choose("berry", held, plant)
            else:
                choose("mulch", mulches, spread)
    ask(game, soil + " What will you do?", acts + ["CANCEL"], act)
