"""Headless Velmire playtest: drives every story beat, trainer and boss
with the engine's GreedyAI (damage-only moves, no switching, up to three
Hyper Potions a battle, heals at clinics), then checks the ending,
epilogue and post-game gift.

    python tools/velmire_playtest.py HERO [SEED] [-v]

HERO is 0 (Wren), 1 (Tamsin) or 2 (Ansel). Prints party levels at each
beat and how many tries each boss took. A real player should do better
than the bot, so a boss the bot clears in a few tries is "medium".
Takes a few minutes per hero."""
import os
import random
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PKMN_NO_SPRITE_FETCH"] = "1"
import pygame  # noqa

from pkmn.battle.ai import GreedyAI
from pkmn.battle.state import P1
from pkmn.game.battle_scene import BattleScene
from pkmn.game.dialog import DialogScene
from pkmn.game.menus.choice import ChoiceScene
from pkmn.game.overworld import OverworldScene, DIRS
from pkmn.game.scene import Game
from pkmn.game.config import A

HERO = int(sys.argv[1]) if len(sys.argv) > 1 else 0
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 1
VERBOSE = "-v" in sys.argv
g = Game(headless=True, seed=SEED, game_dir="examples/velmire", mute=True,
         daynight="day")
ow = OverworldScene(g)
g.push(ow)
st = g.state
log = []
stats = {"battles": 0, "won": 0, "lost": 0, "dialog_pages": 0, "frames": 0, "potions": 0}
choices = []          # queued choice answers


def press_a():
    g.input.press(A)
    g.tick()
    g.input.release(A)


def battle_step(b):
    eng = b.eng
    if b.doubles:
        if b.mode in ("menu", "moves", "d_target"):
            b.pending_actions = GreedyAI(P1, random.Random(1)).choose_actions(
                eng, n=len(eng.active_slots[P1]))
            b._submit_doubles()
            return
        if b.mode == "party":
            b._pick_doubles_replacement(
                GreedyAI(P1, random.Random(1)).choose_replacement(eng))
            return
        if b.mode == "learn":
            mon, _ = b.pending_learns[0]
            b.cursor = len(mon.moves)
        press_a()
        return
    if b.mode == "menu":
        me = eng.active(P1)
        if (not b.wild and me.current_hp < me.max_hp * 0.3
                and st.bag.get("hyper-potion", 0) > 0 and b._potions < 3):
            b._potions += 1
            stats["potions"] += 1
            b._use_item("hyper-potion")
            return
        b._submit(GreedyAI(P1, random.Random(1)).choose_action(eng))
    elif b.mode == "party":
        b._pick_party(GreedyAI(P1, random.Random(1)).choose_replacement(eng))
    elif b.mode == "learn":
        mon, _ = b.pending_learns[0]
        b.cursor = len(mon.moves)              # keep the old moves
        press_a()
    else:
        press_a()


def run(limit=200000):
    """Tick until the overworld is idle (no script, no scenes above)."""
    for _ in range(limit):
        top = g.top
        stats["frames"] += 1
        if isinstance(top, BattleScene):
            if not getattr(top, "_counted", False):
                top._counted = True
                stats["battles"] += 1
                b_name = "wild" if top.wild else "trainer"
                top._name = b_name
                top._potions = 0
            battle_step(top)
            if g.top is not top:
                won = g.last_battle == "p1"
                stats["won" if won else "lost"] += 1
                lv = [m.level for m in st.party]
                log.append(f"  battle {top._name}: {'won' if won else 'LOST'} party={lv}")
                if VERBOSE:
                    print(log[-1])
            continue
        if isinstance(top, ChoiceScene):
            top.cursor = choices.pop(0) if choices else 0
            press_a()
            continue
        if isinstance(top, DialogScene):
            stats["dialog_pages"] += 1
            press_a()
            continue
        if top is ow:
            if ow.script is None and not ow.moving and ow.fade_out is None \
                    and not ow._pending_entry \
                    and not ow.cutscene:
                return
            g.tick()
            continue
        press_a()                                # any other menu: close it
    raise RuntimeError(f"stuck on {g.top}")


def goto(map_id, tile=None):
    ow.load_map(map_id, tile)
    run()


retries = set()


def talk(name, map_id=None):
    """Stand next to `name` on the current (or given) map and press A."""
    st.repel_steps = 10**6
    if map_id:
        goto(map_id)
    npc = next((n for n in ow.npcs if n.name == name and not n.hidden), None)
    if npc is None:
        raise RuntimeError(f"{name} not on {st.map_id}: "
                           f"{[n.name for n in ow.npcs if not n.hidden]}")
    for facing, (dx, dy) in DIRS.items():
        x, y = npc.tile[0] - dx, npc.tile[1] - dy
        if ow._walkable(x, y) or (ow._is_counter(x, y) and ow._walkable(x - dx, y - dy)):
            if ow._is_counter(x, y):
                x, y = x - dx, y - dy
            st.tile = (x, y)
            st.facing = facing
            ow._interact()
            run()
            return
    raise RuntimeError(f"no free side next to {name}")


def fight_all(map_id):
    done = set()
    while True:
        if st.map_id != map_id:
            goto(map_id)
        todo = [n for n in ow.npcs if type(n).__name__ == "Trainer"
                and n.flag not in st.flags and not n.hidden and n.name not in done]
        if not todo:
            return
        n = todo[0]
        able = sorted((m for m in st.party if m.current_hp > 0), key=lambda m: m.level)
        if able:                       # lead with the weakest: spread XP like a player
            st.party.remove(able[0]); st.party.insert(0, able[0])
        before = stats["lost"]
        talk(n.name)
        if stats["lost"] > before:
            print(f"  ! lost to {n.name} on {map_id}; healing and retrying")
            heal()
            if stats["lost"] - before > 0 and n.name in retries:
                done.add(n.name)
            retries.add(n.name)


boss_tries = {}


def boss(name, flag_, map_id=None, tile=None):
    for attempt in range(1, 6):
        if map_id or tile:
            goto(map_id or st.map_id, tile)
        talk(name)
        if flag_ in st.flags:
            boss_tries[name] = attempt
            return
        heal()
    raise AssertionError(f"could not beat {name} in 5 tries")


def heal():
    st.heal_party()
    st.bag["hyper-potion"] = max(st.bag.get("hyper-potion", 0), 6)
    st.bag["revive"] = max(st.bag.get("revive", 0), 2)



def check(flag_):
    assert flag_ in st.flags, f"missing flag {flag_} at {st.map_id}"


def beat(name):
    log.append(f"{name}: party levels {[m.level for m in st.party]}")
    print(log[-1])


# ── the game ─────────────────────────────────────────────────────────
choices[:] = [HERO]
run()
assert st.map_id == "ferrows_landing", st.map_id
check("arrived")
print("hero", st.player_name, [(m.species_id, m.level) for m in st.party])
talk("Capt. Hale", "bureau_post"); check("checked_in")
talk("Old Eel", "eel_shack"); check("got_old_rod")
talk("Pip", "marsh_house")
fight_all("peatwater_causeway")
beat("causeway")
goto("mossgrave_clinic"); heal()
fight_all("mossgrave")
boss("Sister Hesper", "beat_hesper", "mossgrave_chapel")
beat("Hesper")
talk("Mags Thorne", "thorne_house"); check("can_cut")
goto("mossgrave"); talk("Bertie"); check("can_headbutt")
heal()
fight_all("glowcap_wood")
beat("glowcap")
goto("saltreach_clinic"); heal()
fight_all("saltreach")
goto("saltreach")
talk({"Wren": "Tamsin", "Tamsin": "Ansel", "Ansel": "Wren"}[st.player_name])
heal()
boss("Officer Ada", "beat_twins", "saltreach")
beat("twins")
heal()
boss("Capt. Hale", "beat_hale", "saltreach")
beat("Hale")
talk("Director Kade", "bureau_hq"); check("met_kade")
talk("Foreman Rusk", "rusk_office"); check("can_rock_smash")
heal()
fight_all("salt_mine")
fight_all("salt_mine_deep"); check("beat_lute")
beat("Lute")
mine_exit = next(w.to_tile for w in ow.world.get("salt_mine_deep").warps.values()
                 if w.to_map == "lamplight_point")
goto("lamplight_point", mine_exit); check("flats_open")
heal()
talk("Bram Moreau", "lighthouse"); check("can_surf")
goto("lamplight_point")
talk({"Wren": "Ansel", "Tamsin": "Wren", "Ansel": "Tamsin"}[st.player_name])
fight_all("lamplight_point")
heal()
fight_all("brinewhite_flats")
beat("flats")
heal()
goto("tidewrack_shore"); talk("Capt. Hale"); check("can_waterfall")
fight_all("tidewrack_shore")
heal()
fight_all("bellwater_sound")
heal()
fight_all("drowned_chapel")
heal()
beat("pre-Aldous")
boss("Deacon Aldous", "beat_aldous", "belfry")
beat("Aldous")
heal()
boss("Ilse", "beat_bell", "belfry"); check("dawn")
beat("Bell")
run()
print("map after ending:", st.map_id, "epilogue_done" in st.flags)
talk("Ilse", "lighthouse_top"); check("got_bell")
print("\n".join(log[-6:]))
print(stats)
print("boss tries", boss_tries)
