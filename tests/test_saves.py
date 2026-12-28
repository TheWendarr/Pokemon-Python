"""Save slots, the save envelope, format upgrades and the slot picker
(pkmn/game/save.py, pkmn/game/menus/slots.py)."""
import json
import os
from types import SimpleNamespace

import pytest

from pkmn.game import save
from pkmn.game.config import A, B, DOWN, SCALE as S, START
from pkmn.game.dialog import DialogScene
from pkmn.game.menus.slots import SlotsScene
from pkmn.game.overworld import OverworldScene
from pkmn.game.scene import Game
from pkmn.game.title import TitleScene


def press(g, key):
    g.input.press(key)
    g.tick()


def game(**kw):
    kw.setdefault("headless", True)
    kw.setdefault("seed", 4)
    kw.setdefault("mute", True)
    return Game(**kw)


def title_menu(g):
    g.push(TitleScene(g))
    press(g, START)


# ── the file ─────────────────────────────────────────────────────────
def test_envelope_and_backup(tmp_path):
    g = game()
    g.state.money, g.state.playtime = 777, 3725.0
    p = str(tmp_path / "s.json")
    save.write_save(p, g.state, game_id="triad", slot=2, place="Verdant")
    env = json.loads(open(p).read())
    assert env["format"] == save.SAVE_FORMAT and env["game_id"] == "triad"
    assert env["slot"] == 2 and env["playtime"] == 3725.0
    assert env["summary"]["place"] == "Verdant"
    assert env["summary"]["party"][0][0] == g.state.party[0].species_id
    assert env["state"]["money"] == 777
    assert not os.path.exists(p + ".bak")
    g.state.money = 1
    save.write_save(p, g.state, game_id="triad")
    assert json.loads(open(p + ".bak").read())["state"]["money"] == 777
    assert save.format_playtime(3725.0) == "1:02"


def test_old_bare_saves_upgrade(tmp_path):
    g = game()
    p = tmp_path / "old.json"
    p.write_text(json.dumps(g.state.to_dict()))          # format 1
    env = save.read_save(str(p))
    assert env["format"] == save.SAVE_FORMAT and env["game_id"] is None
    st = save.load_game(g.data, str(p))
    assert st.party[0].species_id == g.state.party[0].species_id


def test_unusable_saves_raise_with_a_message(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    with pytest.raises(save.SaveError, match="damaged"):
        save.read_save(str(bad))
    future = tmp_path / "future.json"
    future.write_text(json.dumps({"format": save.SAVE_FORMAT + 1, "state": {}}))
    with pytest.raises(save.SaveError, match="newer"):
        save.read_save(str(future))
    other = {"format": 2, "game_id": "velmire", "state": {"map_id": "x"}}
    with pytest.raises(save.SaveError, match="another game"):
        save.check_game(other, "triad", lambda m: True)


# ── slots through the title screen ───────────────────────────────────
def test_new_game_in_a_slot_then_continue(tmp_path):
    sd = str(tmp_path / "saves")
    g = game(saves_dir=sd)
    assert not g.has_save and [s.empty for s in g.slots] == [True] * save.SLOTS
    title_menu(g)
    press(g, A)                                     # NEW GAME -> picker
    assert isinstance(g.top, SlotsScene) and g.top.mode == "new"
    press(g, DOWN)
    press(g, A)                                     # slot 2 (empty): no question
    assert isinstance(g.top, OverworldScene) and g.slot == 2
    for _ in range(30):
        g.tick()
    assert g.state.playtime > 0
    g.save()
    path = save.slot_path(sd, g.game_id, 2)
    assert os.path.exists(path)
    saved_map = g.state.map_id

    g2 = game(saves_dir=sd)
    assert g2.has_save and not g2.slots[1].empty
    assert g2.slots[1].summary["party"]
    title_menu(g2)
    press(g2, DOWN)                                 # CONTINUE
    press(g2, A)
    assert isinstance(g2.top, SlotsScene) and g2.top.cursor == 1   # first save
    press(g2, A)
    assert isinstance(g2.top, OverworldScene)
    assert g2.state.map_id == saved_map and g2.slot == 2
    assert g2.state.playtime > 0


def test_on_continue_runs_for_saved_games_only(tmp_path):
    older_save = [{"if_flag": "named", "then": [], "else": [
        {"say": "Who are you?"},
        {"set_player": {"name": "Wren"}}, {"set_flag": "named"}]}]

    def boot():
        g = game(saves_dir=str(tmp_path))
        g.manifest["on_continue"] = "older_save"
        read = g.fs.read_json
        g.fs.read_json = lambda path, *a, **kw: (
            {"older_save": older_save} if path == "scripts.json"
            else read(path, *a, **kw))
        title_menu(g)
        return g

    g = boot()
    press(g, A)                                     # NEW GAME, slot 1
    press(g, A)
    for _ in range(5):
        g.tick()
    assert isinstance(g.top, OverworldScene) and not g.state.player_name
    g.save()
    for asked in (True, False):                     # once, then never again
        g = boot()
        press(g, DOWN)                              # CONTINUE
        g.input.release(DOWN)
        press(g, A)
        press(g, A)
        g.tick()
        assert isinstance(g.top, DialogScene) == asked
        while isinstance(g.top, DialogScene):
            press(g, A)
        assert isinstance(g.top, OverworldScene)
        assert g.state.player_name == "Wren"
        g.save()
    ow = g.top
    ow.welcome_back("older_save")
    ow.handle(SimpleNamespace(held=set(), pressed={START}))
    assert g.top is ow                              # no menu before it has run
    ow.update()
    ow.handle(SimpleNamespace(held=set(), pressed={START}))
    assert g.top is not ow


def test_title_time_is_not_playtime(tmp_path):
    g = game(saves_dir=str(tmp_path))
    g.push(TitleScene(g))
    for _ in range(60):
        g.tick()
    assert g.state.playtime == 0


def test_overwriting_a_slot_asks_first(tmp_path):
    sd = str(tmp_path)
    g = game(saves_dir=sd)
    g.new_game_in(1)
    g.state.money = 4242
    g.save()
    g = game(saves_dir=sd)
    title_menu(g)
    press(g, A)                                     # NEW GAME
    picker = g.top
    press(g, A)                                     # slot 1 is used
    assert picker.confirm == 0 and picker.confirm_cursor == 1   # NO first
    press(g, A)                                     # NO
    assert picker.confirm is None and g.top is picker
    press(g, A)
    g.input.press("left")
    g.tick()                                        # -> YES
    press(g, A)
    assert isinstance(g.top, OverworldScene) and g.slot == 1
    assert g.state.money != 4242                    # a fresh game


def test_empty_slots_cant_be_continued(tmp_path):
    sd = str(tmp_path)
    g = game(saves_dir=sd)
    g.new_game_in(3)
    g.save()
    g = game(saves_dir=sd)
    title_menu(g)
    press(g, DOWN)
    press(g, A)                                     # CONTINUE
    picker = g.top
    assert picker.cursor == 2
    press(g, "up")
    press(g, A)                                     # slot 2: empty
    assert g.top is picker
    press(g, B)
    assert isinstance(g.top, TitleScene)


def test_another_games_slot_shows_why(tmp_path):
    sd = str(tmp_path)
    g = game(saves_dir=sd)
    p = save.slot_path(sd, g.game_id, 1)
    os.makedirs(os.path.dirname(p))
    with open(p, "w") as f:
        json.dump({"format": 2, "game_id": "velmire",
                   "state": g.state.to_dict()}, f)
    g = game(saves_dir=sd)
    assert g.slots[0].empty and "another game" in g.slots[0].error
    assert not g.has_save


def test_old_single_file_save_moves_into_slot_one(tmp_path):
    legacy = tmp_path / "save.json"
    g = game()
    g.state.money = 9001
    legacy.write_text(json.dumps(g.state.to_dict()))   # what 1.0 wrote
    before = legacy.read_text()
    sd = str(tmp_path / "saves")
    g = game(saves_dir=sd, legacy_saves=(str(legacy),))
    assert g.has_save and not g.slots[0].empty
    assert "slot 1" in g.save_note
    assert legacy.read_text() == before             # left as it was
    g.load_slot(1)
    assert g.state.money == 9001
    # a second start doesn't import again over the slot
    g.state.money = 5
    g.save()
    g = game(saves_dir=sd, legacy_saves=(str(legacy),))
    assert not g.save_note
    g.load_slot(1)
    assert g.state.money == 5


def test_another_games_legacy_file_is_not_imported(tmp_path):
    triad = game()
    triad.state.map_id = "route_canopy"
    legacy = tmp_path / "save.json"
    legacy.write_text(json.dumps(triad.state.to_dict()))
    g = game(game_dir="examples/velmire", saves_dir=str(tmp_path / "s"),
             legacy_saves=(str(legacy),))
    assert not g.has_save


def test_picker_draws_every_kind_of_slot(tmp_path):
    sd = str(tmp_path)
    g = game(saves_dir=sd)
    g.new_game_in(1)
    g.save()
    p = save.slot_path(sd, g.game_id, 3)
    with open(p, "w") as f:
        f.write("{broken")
    g.refresh_slots()
    assert g.slots[2].error and g.slots[1].empty
    for mode in ("load", "new"):
        g.push(SlotsScene(g, mode, lambda n: None))
        g.draw()
        g.pop()


def test_a_full_party_leaves_the_text_of_its_card_alone(tmp_path, monkeypatch):
    """Six Pokemon used to be drawn over the place and the time."""
    from pkmn.game.menus import slots
    g = game(saves_dir=str(tmp_path))
    g.new_game_in(1)
    mon = g.state.party[0]
    g.state.party[:] = [mon] * 6
    mon.level, g.state.playtime = 100, 36 * 3600
    monkeypatch.setattr(g, "place_name", lambda: "Verdant Bluff")
    g.save()
    g.refresh_slots()
    sc, seen = SlotsScene(g, "load", lambda n: None), []
    draw = sc._draw_party
    sc._draw_party = lambda surf, card, party, need: seen.append(
        (need, draw(surf, card, party, need), len(party), card)) or seen[-1][1]
    g.push(sc)
    g.draw()
    need, left, n, card = seen[0]
    assert n == 6 and need < left < card.right
    # a small party keeps its row, with the levels below
    assert draw(g.canvas, card, [("pikachu", 5)] * 2, need) > left
    # and a name that is too long is cut, not drawn under the party
    texts = []
    monkeypatch.setattr(slots, "fit_text",
                        lambda f, t, w: texts.append((t, w)) or t)
    g.draw()
    assert dict(texts)["Verdant Bluff"] < left - card.x


def test_the_badge_count_is_never_cut(tmp_path, monkeypatch):
    """Five Pokemon and one badge used to read "TIME 5:02   BAD..."."""
    from pkmn.game.menus import slots
    g = game(saves_dir=str(tmp_path))
    g.new_game_in(1)
    mon = g.state.party[0]
    monkeypatch.setattr(g, "place_name", lambda: "Verdant Bluff")
    cut, short = [], []
    fit, draw = slots.fit_text, SlotsScene._draw_short_meta
    monkeypatch.setattr(slots, "fit_text", lambda f, t, w: cut.append(t)
                        if fit(f, t, w) != t else None or fit(f, t, w))
    monkeypatch.setattr(SlotsScene, "_draw_short_meta", lambda self, *a: (
        short.append(a[3:6]), draw(self, *a)))
    for n in range(1, 7):
        for level, hours, badges in ((14, 5, 1), (45, 36, 8), (100, 999, 16)):
            g.state.party[:] = [mon] * n
            mon.level, g.state.playtime = level, hours * 3600
            g.state.badges = {f"b{i}" for i in range(badges)}
            g.save()
            g.refresh_slots()
            short.clear()
            g.push(SlotsScene(g, "load", lambda n: None))
            g.draw()
            g.pop()
            assert not cut, (n, level, badges)
            assert n < 5 or short
            for room, time, count in short:      # the longest it can be
                font = g.assets.font
                assert font.size(f"{time}{count}")[0] + 17 * S <= room
    g.state.party[:] = [mon] * 2                 # room enough: in words
    mon.level, g.state.playtime = 14, 3600
    g.save()
    g.refresh_slots()
    short.clear()
    g.push(SlotsScene(g, "load", lambda n: None))
    g.draw()
    assert not short


def test_a_save_made_in_a_house_says_which_town(tmp_path):
    """The card's place used to be empty for a room without a name."""
    g = game(game_dir="examples/velmire", saves_dir=str(tmp_path))
    ow = OverworldScene(g)
    g.push(ow)
    world = ow.world
    houses = [m[:-4] for m in os.listdir("examples/velmire/maps")
              if m.endswith(".tmx")]
    houses = [m for m in houses
              if world.get(m).warps and not world.get(m).is_seamless
              and not any(world.get(m).props.get(k)
                          for k in ("place", "fly_name", "name"))]
    assert houses
    for m in houses:
        ow.load_map(m)
        assert g.place_name(), m


# ── a map that changed under a save ──────────────────────────────────
def test_a_save_walled_in_by_an_update_starts_on_open_ground(monkeypatch):
    from pkmn.game.tilemap import TileMap
    g = game()
    g.state.tile = OverworldScene(g).map.spawn
    x, y = g.state.tile
    assert OverworldScene(g).game.state.tile == (x, y)
    old = TileMap.blocked
    wall = {(x, y)}
    monkeypatch.setattr(TileMap, "blocked", lambda self, a, b, z=0: (a, b) in wall or old(self, a, b, z))
    assert OverworldScene(g).game.state.tile == (x, y)        # solid, but there is a way out
    wall |= {(x + u, y + v) for u in (-1, 0, 1) for v in (-1, 0, 1)}
    sc = OverworldScene(g)
    a, b = g.state.tile
    assert (a, b) not in wall and not sc.map.blocked(a, b)
    assert max(abs(a - x), abs(b - y)) <= 3
    assert any(sc._walkable(a + u, b + v) for u, v in ((0, 1), (1, 0), (0, -1), (-1, 0)))
