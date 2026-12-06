"""Build the Velmire region (examples/velmire/): "The Long Quiet".

A delta asleep for 23 days, a cordon, a choir with lanterns and a child
who doesn't want to wake up. See examples/velmire/STORY.md.

    python tools/make_velmire_region.py

Writes tiles.png/.tsx, maps/*.tmx, every character sheet, game.json,
scripts.json and encounters.json. Map layouts live here as ASCII (see
tools/velmire_maps.py for the legend); dialogue and events live in
tools/velmire_story.py.
"""
from __future__ import annotations

import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import velmire_art as V  # noqa: E402
import velmire_story as story  # noqa: E402
from velmire_maps import Map, Region  # noqa: E402

OUT = "examples/velmire"


# ── object helpers ───────────────────────────────────────────────────

def npc(display, sprite, script=None, dialog=None, facing="down", **kw):
    p = {"display": display, "facing": facing, "sprite": sprite}
    if script:
        p["script"] = script
    else:
        p["dialog"] = dialog or "..."
    p.update(kw)
    return {"npc": p}


def sleeper(display="Sleeper", sprite="npc-sleeper1", line=None, **kw):
    line = line or "Zzz... ...can you hear the bell?"
    return npc(display, sprite, dialog=line, visible_unless="dawn", **kw)


# Route trainers sit a couple of levels under the player's expected curve;
# the story bosses (in velmire_story.py) are the ones that bite.
ROUTE_LEVEL_SHIFT = -2


def _shift_party(party):
    if isinstance(party, list):
        return [dict(m, level=m["level"] + ROUTE_LEVEL_SHIFT) for m in party]
    out = []
    for p in party.split("|"):
        sp, rest = p.split(":", 1)
        lv, _, tail = rest.partition("@")
        out.append(f"{sp}:{int(lv) + ROUTE_LEVEL_SHIFT}" + (f"@{tail}" if tail else ""))
    return "|".join(out)


def trainer(display, sprite, party, flag, before, after, facing="down",
            sight=4, prize=None, **kw):
    party = _shift_party(party)
    if isinstance(party, list):
        party = json.dumps(party)
        lv = max(m["level"] for m in json.loads(party))
    else:
        lv = max(int(p.split(":")[1].split("@")[0]) for p in party.split("|"))
    p = {"display": display, "sprite": sprite, "facing": facing,
         "sight": sight, "party": party, "flag": flag,
         "prize": prize if prize is not None else lv * 60,
         "before": before, "after": after}
    p.update(kw)
    return {"trainer": p}


def sign(text):
    return {"sign": {"dialog": text}, "tile": "sign"}


def trig(script, when="step", unless=None, **kw):
    p = {"script": script, "when": when}
    if unless:
        p["unless_flag"] = unless
    p.update(kw)
    return {"trigger": p}


def door(style, room, mk="m"):
    return {"bldg": style, "to": (room, mk)}


def both(*specs):
    out = {}
    for s in specs:
        out.update(s)
    return out


HEAL = {
    "landing": {"map": "landing_clinic", "tile": [5, 6]},
    "mossgrave": {"map": "mossgrave_clinic", "tile": [5, 6]},
    "saltreach": {"map": "saltreach_clinic", "tile": [5, 6]},
    "lamplight": {"map": "lamplight_clinic", "tile": [5, 6]},
    "bellwater": {"map": "bellwater_sound", "tile": [16, 29]},
}


def props(music="route", heal="landing", **kw):
    p = {"music": music, "heal_point": HEAL[heal]}
    p.update(kw)
    return p


# ── the night ferry ──────────────────────────────────────────────────

def marguerite(R):
    R.add(Map("marguerite", [
        "~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~~~~~~~~~~~",
        "~~||||||||||||||~~",
        "~~|CU...b...CC.|~~",
        "~~|............|~~",
        "~~|...c.a.e....|~~",
        "~~|1....d......|~~",
        "~~|U..........C|~~",
        "~~|...C........|~~",
        "~~||||||||||||||~~",
        "~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~~~~~~~~~~~",
    ], ground="deck", water="sea", props=props(
        music="title", weather="rain", battle_bg="water",
        border=0), markers={
        "a": {"spawn": {}},
        "b": npc("Capt. Brask", "npc-brask", "brask_deck"),
        "c": npc("Wren", "hero-wren", "deck_wren", facing="up",
                 visible_unless="hero_wren"),
        "d": npc("Tamsin", "hero-tamsin", "deck_tamsin", facing="up",
                 visible_unless="hero_tamsin"),
        "e": npc("Ansel", "hero-ansel", "deck_ansel", facing="up",
                 visible_unless="hero_ansel"),
        "1": trig("prologue", "autorun", unless="chose_hero"),
    }))


# ── 1. Ferrow's Landing ──────────────────────────────────────────────

def ferrows_landing(R):
    R.add(Map("ferrows_landing", [
        "TTTTTTTTTTTTTTX::XTTTTTTTTTTTTTT",
        "TTTTTTTTTTTTTTX::XTTTTTTTTTTTTTT",
        "TT%%%%%.......L11L......%%%%TTTT",
        "TT%%%%%......k.::.......%%%%.TTT",
        "TT%%b%%..n.....::.......%%c%.TTT",
        "TT..:..........::.........:..TTT",
        "TT..::::::::::::::::::::::::.TTT",
        "TT............::..............TT",
        "TT....%%%%....::....%%%%......TT",
        "TT.*..%%%%....::....%%%%..*...TT",
        "TT....%d%%...p::....%e%%......TT",
        "TT.....:......::.....:........TT",
        "TT.....::::::::::::::::.......TT",
        "TT*...........::..........*...TT",
        "TT..%%%%......::......%%%%....TT",
        "TT..%%%%......::......%%%%....TT",
        "TT..%f%%..q...::......%%g%....TT",
        "TT...:........::........:.....TT",
        "TT...:::::::::::::::::::::....TT",
        "TTJJ.......C.U.::....%%%..s...TT",
        "TT.L...........::....%%%..L...TT",
        "TT....t........::....%h%......TT",
        "TT::::::::::::::::::::::::::::TT",
        "~~~~~~~~~~~~~~~==~~~~~~~~~~~~~~~",
        "~~~~~~~~~~~~~~~=i~~~~~~~~~~~~~~~",
        "~~~~~~~~~~~~~~~==P~~~~~~~~~~~~~~",
    ], ground="grass", path="cobble", water="sea", tree="conifer",
        props=props(music="town", weather="rain", fly_name="Ferrow's Landing"),
        markers={
        "1": trig("gate_check", unless="checked_in"),
        "k": npc("Officer Brin", "npc-officer", "officer_brin", facing="down"),
        "b": door("bureau", "bureau_post"),
        "c": door("house", "landing_house"),
        "n": sign("FERROW'S LANDING|Ferry quay south. Peatwater Causeway north."
                  "|A note is pinned over the words: 'BY ORDER OF THE CORDON"
                  " BUREAU: NO TRAVEL NORTH WITHOUT A PASS.'"),
        "d": door("clinic", "landing_clinic"),
        "e": door("market", "landing_market"),
        "p": sleeper("Postman", "npc-sleeper2",
                     "He's asleep on his feet against the wall, mailbag"
                     " still on his shoulder.|...the bell... ...the bell..."),
        "f": door("thatch", "marsh_house"),
        "g": door("cottage", "landing_cottage"),
        "q": both(sleeper("Fishwife", "npc-sleeper3",
                          "Zzz... Tide's in... ...hear it ringing?"),
                  {}),
        "h": door("thatch", "eel_shack"),
        "s": npc("Dockhand", "npc-man", "landing_dockhand", facing="left"),
        "t": npc("Lamplighter", "npc-oldman", "landing_lamplighter"),
        "i": both({"tile": "board_v"}, trig("arrive_landing", "autorun",
                                             unless="arrived")),
    }, objects=[
        ("trigger", 0, 25, {"script": "epilogue", "when": "autorun",
                            "unless_flag": "epilogue_done"}),
        ("npc", 16, 22, {"display": "Pip", "sprite": "npc-pip-awake",
                         "facing": "up", "script": "pip_dawn",
                         "visible_if": "dawn"}),
        ("npc", 9, 7, {"display": "Officer Hale", "sprite": "npc-hale",
                       "facing": "down", "script": "hale_postgame",
                       "visible_if": "dawn"}),
    ]))


def landing_rooms(R):
    clinic(R, "landing_clinic", "ferrows_landing", "d", "Nurse Odile",
           "landing", "heal_landing")
    R.add(Map("landing_market", [
        "############",
        "#JJK..JJ..P#",
        "#..........#",
        "#.CCC......#",
        "#.k........#",
        "#......T...#",
        "#....n.....#",
        "#....m.....#",
    ], room=True, ground="wood", props=props(music="town", battle_bg="indoor"),
        markers={
        "m": {"tile": "mat", "to": ("ferrows_landing", "e")},
        "k": npc("Clerk Hollis", "npc-clerk", "shop_landing"),
        "n": npc("Rationer", "npc-officer2", "landing_rationer", facing="left"),
    }))
    R.add(Map("bureau_post", [
        "##############",
        "#KKY.Q..YKK..#",
        "#............#",
        "#..CCCC...T..#",
        "#..........H.#",
        "#.....h......#",
        "#.!!.......P.#",
        "#.!....c.....#",
        "#............#",
        "#......m.....#",
    ], room=True, ground="wood", wall="wall_stone",
        props=props(music="town", battle_bg="indoor"), markers={
        "m": {"tile": "mat", "to": ("ferrows_landing", "b")},
        "h": npc("Capt. Hale", "npc-hale", "hale_post", visible_unless="left_landing"),
        "c": npc("Clerk Sallow", "npc-officer2", "bureau_clerk", facing="right"),
    }))
    R.add(Map("marsh_house", [
        "##########",
        "#BKY.F..B#",
        "#E......E#",
        "#........#",
        "#..T.....#",
        "#..H..P..#",
        "#....m...#",
    ], room=True, ground="wood", props=props(music="town", battle_bg="indoor"),
        markers={
        "m": {"tile": "mat", "to": ("ferrows_landing", "f")},
    }, objects=[
        ("npc", 1, 3, {"display": "Pip", "sprite": "npc-pip", "facing": "down",
                       "script": "pip_asleep", "visible_unless": "dawn"}),
        ("npc", 6, 3, {"display": "Mother Marsh", "sprite": "npc-sleeper3",
                       "facing": "down", "dialog": "Tamsin's mother, asleep in"
                       " the chair by the cold stove.|...Tam? ...Tam, the"
                       " bell's ringing for supper...",
                       "visible_unless": "dawn"}),
        ("npc", 6, 4, {"display": "Mother Marsh", "sprite": "npc-woman",
                       "facing": "down", "script": "marsh_mother_dawn",
                       "visible_if": "dawn"}),
    ]))
    R.add(Map("landing_cottage", [
        "##########",
        "#KY..YB.B#",
        "#.....E.E#",
        "#..T.....#",
        "#.HTH....#",
        "#......P.#",
        "#...m....#",
    ], room=True, ground="wood", props=props(music="town", battle_bg="indoor"),
        markers={
        "m": {"tile": "mat", "to": ("ferrows_landing", "g")},
    }, objects=[
        ("npc", 2, 4, {"display": "Grandfather", "sprite": "npc-sleeper4",
                       "facing": "down", "visible_unless": "dawn",
                       "dialog": "He fell asleep at the table mid-letter. The"
                       " page reads: '...and if the Bureau floods us like"
                       " they did Bellwater, I'll'"}),
        ("npc", 4, 4, {"display": "Grandfather", "sprite": "npc-oldman",
                       "facing": "left", "visible_if": "dawn",
                       "script": "cottage_dawn"}),
        ("sign", 5, 1, {"dialog": "A calendar. Twenty-three days are crossed"
                        " out, then nothing."}),
    ]))
    R.add(Map("landing_house", [
        "##########",
        "#BY..KK.P#",
        "#E.......#",
        "#..TH....#",
        "#........#",
        "#.....R..#",
        "#.m......#",
    ], room=True, ground="wood", props=props(music="town", battle_bg="indoor"),
        markers={
        "m": {"tile": "mat", "to": ("ferrows_landing", "c")},
    }, objects=[
        ("npc", 6, 3, {"display": "Scholar Ivo", "sprite": "npc-scholar",
                       "facing": "down", "script": "scholar_ivo"}),
    ]))
    R.add(Map("eel_shack", [
        "########",
        "#J?.F.!#",
        "#......#",
        "#.T....#",
        "#......#",
        "#..m...#",
    ], room=True, ground="wood", props=props(music="town", battle_bg="indoor"),
        markers={"m": {"tile": "mat", "to": ("ferrows_landing", "h")}},
        objects=[("npc", 4, 2, {"display": "Old Eel", "sprite": "npc-eel",
                                "facing": "down", "script": "eel"})]))


def clinic(R, name, town, mk, nurse, heal, script):
    R.add(Map(name, [
        "##########",
        "#K.Y+Y.QP#",
        "#........#",
        "#..CCCC..#",
        "#........#",
        "#.H....H.#",
        "#.T....T.#",
        "#....m...#",
    ], room=True, ground="tile", wall="wall_clinic",
        props=props(music="town", heal=heal, battle_bg="indoor"), markers={
        "m": {"tile": "mat", "to": (town, mk)},
    }, objects=[("npc", 5, 2, {"display": nurse, "sprite": "npc-nurse",
                               "facing": "down", "script": script}),
                ("sign", 7, 1, {"script": "clinic_pc"})]))


# ── 2. Peatwater Causeway ────────────────────────────────────────────

def causeway(R):
    R.add(Map("peatwater_causeway", [
        "TTTTTTTTTTT::TTTTTTTTTTTTT",
        "TTTTTTTT...::...TTTTTTTTTT",
        "TTTT,,,,...::....,,,,TTTTT",
        "TT~~~~~~~~~==~~~~~~~~~~~TT",
        "TT~~~O~~~~~==~~~~O~~~~~~TT",
        "TT~~~~~~~~~==~~~~~~~~~~~TT",
        "TT~~I.....d==~~~~~~~~~~~TT",
        "TT~~..,,,...=~~~~~~I~~~~TT",
        "TT~~..,,,,...~~~~~..,,~~TT",
        "TT~~~.,,,..==~~~~~.,,,~~TT",
        "TT~~~~~~~~~==~~~O~~..,~~TT",
        "TT~~~~O~~~~==~~~~~~~~~~~TT",
        "TT~~~~~~~~~==------=~~~~TT",
        "TT~~~~~~~~~~~~~~~~~=~~~~TT",
        "TT~~~~~~~~~~~~~~~~~=~~~~TT",
        "TT~~I.....~~~~~~~~~=~~~~TT",
        "TT~~.,,,,.~~~~~...c..~~~TT",
        "TT~~.,,,,..----=..,,..~~TT",
        "TT~~..f...~~~~~=..,,,..~TT",
        "TT~~~~~~~~~~~~~=...I..~~TT",
        "TT~~~O~~~~~~~~~=~~~~~~~~TT",
        "TT~~~~~~~~~~~~~=~~~~O~~~TT",
        "TT~~~~~~~~=-----~~~~~~~~TT",
        "TT~~~~~~~~=~~~~~~~~~~~~~TT",
        "TT~~...g..=..~~~~~~~~~~~TT",
        "TT~~.,,,,....,,,...e..~~TT",
        "TT~~.,,,,.N..,,,,.....~~TT",
        "TT~~I.,,,....,,,..,,,.~~TT",
        "TT~~~....=.......,,,..~~TT",
        "TT~~~~~~~=~~~~~~~~~~~~~~TT",
        "TT~~O~~~~=~~~~~~~~~O~~~~TT",
        "TT~~~~~~~=~~~~~~h~~~~~~~TT",
        "TT~~~~~~~=--------=~~~~~TT",
        "TT~~~~~~~~~~~~~~~~=~~~~~TT",
        "TT~~~~O~~~~~~~~~~~=~~~~~TT",
        "TT~~..,,,......k..=..~~~TT",
        "TT~~.,,,,..I....,,:...~~TT",
        "TT~~..,,,..,,,,.,,:...~~TT",
        "TTTT.......,,,,...:...TTTT",
        "TTTTTT..........:::..TTTTT",
        "TTTTTTTTTTTTTTTT::TTTTTTTT",
    ], ground="peat", path="dirt", water="bog", tall="sedge", tree="conifer",
        props=props(weather="rain", battle_bg="forest", encounter_chance=8,
                    fly_name=""),
        markers={
        "d": trainer("Bog Guide Fen", "npc-guide",
                     "quagsire:41|toxicroak:42", "beat_fen",
                     "Fen: Bog's been quiet a month. Quiet's when it eats"
                     " you. Show me you can handle it!",
                     "Fen: Fair enough. Keep to the boards past the"
                     " lilies.", facing="right", sight=3),
        "c": trainer("Officer Pell", "npc-officer",
                     "hypno:41|murkrow:41|hypno:42", "beat_pell",
                     "Pell: Insomnia's the only reason I'm standing. Pass"
                     " or no pass, I've got to check you!",
                     "Pell: My Hypno hasn't slept in a month either. We're"
                     " both a bit cranky.", facing="left", sight=4),
        "f": trainer("Fisher Corwin", "npc-fisher",
                     "whiscash:41|seaking:40|stunfisk:41", "beat_corwin",
                     "Corwin: Fish don't sleep. Not properly. Wanna see?",
                     "Corwin: Stunfisk on the flats down south, they say."
                     " Never seen one that wasn't asleep till now.",
                     facing="down", sight=3),
        "e": trainer("Bog Guide Oona", "npc-guide2",
                     "lombre:41|ludicolo:43", "beat_oona",
                     "Oona: Another one through the cordon? The bog's not"
                     " a road, it's a mouth!",
                     "Oona: Mossgrave's past the cattails. Mind the"
                     " singing.", facing="left", sight=4),
        "g": trainer("Birdwatcher Lark", "npc-lass",
                     "noctowl:41|swellow:41|murkrow:41", "beat_lark",
                     "Lark: Noctowl don't sleep at night, did you know?"
                     " Neither do I now!",
                     "Lark: Saw lanterns over the water last night. Moving"
                     " north. Humming.", facing="right", sight=3),
        "h": dict(tile="board_h", **trainer("Officer Dane", "npc-officer2",
                     "primeape:42|electabuzz:42", "beat_dane",
                     "Dane: Halt! Bureau checkpoint. Vital Spirit means"
                     " we don't nod off. It also means we don't back down!",
                     "Dane: Fine, fine. If you see the Choir, report it.",
                     facing="down", sight=2)),
        "k": sleeper("Officer Moll", "npc-sleeper-officer",
                     "A Bureau officer, asleep at his post. His Pokemon"
                     " is asleep too. Its ability was supposed to be"
                     " Insomnia.|...the bell... it's my turn on the bell..."),
    }))
    m = R.maps["peatwater_causeway"]
    m.extra += [("sign", 10, 26, {"dialog": "PEATWATER CAUSEWAY|North:"
                                  " Mossgrave. South: Ferrow's Landing."
                                  "|Keep to the boards."}),
                ("trigger", 11, 1, {"script": "causeway_lanterns",
                                    "when": "step", "time": "night,evening"}),
                ("trigger", 12, 1, {"script": "causeway_lanterns",
                                    "when": "step", "time": "night,evening"})]


# ── 3. Mossgrave ─────────────────────────────────────────────────────

def mossgrave(R):
    R.add(Map("mossgrave", [
        "TTTTTTTTTTTTTBBTTTTTTTTTTTTT",
        "TTTTTTTTTTTTT::GTTTTTTTTTTTT",
        "TTG%%%%%%..A.::......GTTTTTT",
        "TT.%%%%%%....::..L....%%%%TT",
        "TT.%%%%%%....::.......%%%%TT",
        "TT.%%%c%%.....:.......%%%%TT",
        "TT.A..:.......::......%b%%TT",
        "TT....::::::::::::::::::..TT",
        "TTG.........*.::.....*...GTT",
        "TT..%%%%..Y...::...%%%%...TT",
        "TT..%%%%......::...%%%%...TT",
        "TT..%d%%...A..::...%%e%.A.TT",
        "TT...:........::.....:....TT",
        "TT...:::::::::::::::::....TT",
        "TTG.....s.....::....G.....TT",
        "TTTG...A......::......A..GTT",
        "TTTTTTTTTTTTT::TTTTTTTTTTTTT",
    ], ground="moss", path="dirt", tree="conifer", deco="small_caps",
        props=props(music="town", heal="mossgrave", battle_bg="forest",
                    fly_name="Mossgrave"),
        markers={
        "c": door("chapel", "mossgrave_chapel"),
        "b": door("thatch", "thorne_house"),
        "d": door("clinic", "mossgrave_clinic"),
        "e": door("cottage", "mossgrave_house"),
        "s": sleeper("Woodcutter", "npc-sleeper4",
                     "Asleep against a glowcap, axe across his knees."
                     "|...hush... it's nearly ringing..."),
    }, objects=[
        ("npc", 11, 9, {"display": "Bertie", "sprite": "npc-boy",
                        "facing": "left", "script": "headbutt_boy"}),
        ("sign", 9, 12, {"dialog": "MOSSGRAVE|'Where the wood keeps its"
                         " own light.'|North: Glowcap Wood. South:"
                         " Peatwater Causeway."}),
        ("npc", 12, 2, {"display": "Choir Acolyte", "sprite": "npc-choir",
                        "facing": "down", "script": "mossgrave_gate",
                        "visible_unless": "beat_hesper"}),
        ("trainer", 19, 6, {"display": "Acolyte Rue", "sprite": "npc-choir2",
                            "facing": "left", "sight": 3,
                            "party": "dusclops:41|munna:40", "prize": 2580,
                            "flag": "beat_rue",
                            "before": "Rue: Shh. Don't you hear it? You will.",
                            "after": "Rue: The Sister will sing you home."}),
        ("npc", 22, 14, {"display": "Villager", "sprite": "npc-woman",
                         "facing": "down", "script": "mossgrave_villager_dawn",
                         "visible_if": "dawn"}),
    ]))
    R.maps["mossgrave"].markers["_steeples"] = {(6, 0): "top", (6, 1): "body"}


def mossgrave_rooms(R):
    clinic(R, "mossgrave_clinic", "mossgrave", "d", "Nurse Fennick",
           "mossgrave", "heal_mossgrave")
    R.add(Map("mossgrave_chapel", [
        "############",
        "#SS..AA..SS#",
        "#..........#",
        "#==.==.==.=#",
        "#..........#",
        "#==.==.==.=#",
        "#..........#",
        "#==.==.==.=#",
        "#.....m....#",
    ], room=True, ground="stone", wall="wall_stone",
        props=props(music="town", heal="mossgrave", battle_bg="indoor"),
        markers={"m": {"tile": "mat", "to": ("mossgrave", "c")}},
        objects=[
        ("npc", 6, 2, {"display": "Sister Hesper", "sprite": "npc-hesper",
                       "facing": "down", "script": "hesper"}),
        ("npc", 3, 4, {"display": "Sleeper", "sprite": "npc-sleeper1",
                       "facing": "down", "visible_unless": "dawn",
                       "dialog": "Laid out in the aisle with a blanket. Someone"
                       " has folded their hands."}),
        ("npc", 8, 6, {"display": "Sleeper", "sprite": "npc-sleeper2",
                       "facing": "down", "visible_unless": "dawn",
                       "dialog": "...Mum? ...I'm coming, Mum, wait for me..."}),
    ]))
    R.add(Map("thorne_house", [
        "##########",
        "#JJF.YJJP#",
        "#........#",
        "#.TT..CC.#",
        "#.H......#",
        "#......P.#",
        "#...m....#",
    ], room=True, ground="wood", props=props(music="town", heal="mossgrave",
                                             battle_bg="indoor"),
        markers={"m": {"tile": "mat", "to": ("mossgrave", "b")}},
        objects=[("npc", 6, 2, {"display": "Mags Thorne", "sprite": "npc-mags",
                                "facing": "down", "script": "mags"})]))
    R.add(Map("mossgrave_house", [
        "##########",
        "#B.Y.KK..#",
        "#E.......#",
        "#...T....#",
        "#..HTH...#",
        "#......P.#",
        "#.....m..#",
    ], room=True, ground="wood", props=props(music="town", heal="mossgrave",
                                             battle_bg="indoor"),
        markers={"m": {"tile": "mat", "to": ("mossgrave", "e")}},
        objects=[("npc", 1, 3, {"display": "Mrs. Aster", "sprite": "npc-woman",
                                "facing": "right", "script": "mrs_aster"})]))


# ── 4. Glowcap Wood ──────────────────────────────────────────────────

def glowcap_wood(R):
    R.add(Map("glowcap_wood", [
        "TTTTTTTTTTTTTTTT::TTTTTTTTTTTT",
        "TTTGG.....,,,,..::....,,GGTTTT",
        "TTG...GG..,,,,..::.d..,,,,.GTT",
        "TT..A.GG........::....,,,,..TT",
        "TT,,..TTTTTTTBTTTTT..,,,,..GTT",
        "TT,,,..TTTTTT.TTTTT.........TT",
        "TTG,,,...Y.....YTTTGGG...B..TT",
        "TTTG..E..,,,,.....TTTT..A...TT",
        "TTTTT...,,,,,..c...TT...,,,TTT",
        "TTTTTTB..,,,..TTTT.TT..,,,,TTT",
        "TT.....A....TTTTT...B..,,,..TT",
        "TT..GG...,,,,.....TTTTTTT...TT",
        "TT.,,,,.E.,,,,.Y...TTTTTT...TT",
        "TT,,,,,...,,..TTT...,,,,....TT",
        "TTT,,,....b..TTTT.,,,,,...G.TT",
        "TTTT...TTTTTTTTTT..,,,....TTTT",
        "TTTTB..TTTTTTTTTTTT...A...TTTT",
        "TTG.....,,,,.....GGT..E...GTTT",
        "TT..A...,,,,,..Y...TTTT.....TT",
        "TT,,,,..,,,..TTTTT..TT..,,,,TT",
        "TT,,,,....a..TTTTT......,,,,TT",
        "TTT,,..GG.....TTTT..e...,,,TTT",
        "TTTTG...GG....TTTTT......GTTTT",
        "TTTTTTT......TTTTTTTT...TTTTTT",
        "TTTTTTTT...BTTTTTTTTT...TTTTTT",
        "TTTTTTTTT..TTTTTTTTTT.f.TTTTTT",
        "TTTTTTTTT..,,,,..........TTTTT",
        "TTTTTTTTTG.,,,,.Y..A.....TTTTT",
        "TTTTTTTTTT...........GTTTTTTTT",
        "TTTTTTTTTTTTT::TTTTTTTTTTTTTTT",
    ], ground="moss", path="moss", tall="glowgrass", tree="conifer",
        deco="small_caps",
        props=props(heal="mossgrave", battle_bg="forest", encounter_chance=8),
        markers={
        "d": trainer("Officer Vey", "npc-officer", "vigoroth:44|delibird:43",
                     "beat_vey",
                     "Vey: These crates are Bureau property. So's this"
                     " road!", "Vey: Just doing what Saltreach tells us.",
                     facing="left", sight=4),
        "c": trainer("Mycologist Wen", "npc-scholar2",
                     "amoonguss:44|breloom:43|parasect:43", "beat_wen",
                     "Wen: The caps have been glowing brighter since the"
                     " Quiet. Help me test a theory!",
                     "Wen: Spores aren't the cause. I checked. I wish they"
                     " were; spores I understand.", facing="down", sight=3),
        "b": trainer("Ranger Ashby", "npc-ranger", "leavanny:44|vespiquen:44",
                     "beat_ashby",
                     "Ashby: The Munna in here used to sleep all day. Now"
                     " they float off toward the coast. All of them.",
                     "Ashby: The Bureau's trapping them. Says they're the"
                     " cause.", facing="right", sight=4),
        "a": trainer("Acolyte Sorrel", "npc-choir", "banette:44|lampent:43",
                     "beat_sorrel",
                     "Sorrel: The Sister sent word ahead of you. You took"
                     " her hymn. Give it back!",
                     "Sorrel: You can stop us singing. You can't stop the"
                     " bell.", facing="right", sight=4),
        "e": trainer("Officer Tamm", "npc-officer2",
                     "electabuzz:44|magmar:44", "beat_tamm",
                     "Tamm: Another Munna-hugger? Saltreach is that way,"
                     " but you'll go through me!",
                     "Tamm: Director Kade'll sort you out.", facing="down",
                     sight=4),
        "f": npc("Crated Munna", "npc-crate", "munna_crate"),
    }))


# ── 5. Saltreach ─────────────────────────────────────────────────────

def saltreach(R):
    R.add(Map("saltreach", [
        "^^^^^^^^^^^^^XX::XX^^^^^^^^^^^^^",
        "^^^^^^^^^^^^^..::..^^^^^^^^^^^^^",
        "^^^S.......X...::...X......S^^^^",
        "^^x^n..%%%%%%..::...........L.^^",
        "^^R....%%%%%%..::..%%%%%....S.^^",
        "^^.L...%%%%%%..::..%%%%%......^^",
        "^^.....%%%b%%..::..%%c%%..S...^^",
        "^^........:....::....:........^^",
        "^^.::::::::::::::::::::::::::.^^",
        "^^.:........q*.::.*...........^^",
        "^^.:..FFFFFFFF.::..%%%%..%%%%.^^",
        "^^.:..F......F.::..%%%%..%%%%.^^",
        "^^.:..F.....yF.::..%d%%..%%e%.^^",
        "^^.:..F......F.::....:.....:..^^",
        "^^.:..FFFF:FFF.::....:::::::..^^",
        "^^.:......:....::...........S.^^",
        "^^.::::::::::::::::::::::::...^^",
        "^^S.....%%%%...::.....L.......^^",
        "^^......%%%%...::.......CCU...^^",
        "^^......%%g%...::...........S.^^",
        "^^...L....:....::......S......^^",
        "^^^..S....::::::::.........^^^^^",
        "^^^^^^^^^^^^^^::^^^^^^^^^^^^^^^^",
    ], ground="salt", path="cobble", tree="cliff_salt", cliff="cliff_salt",
        deco="flowers_w",
        props=props(music="town", heal="saltreach", weather="sun",
                    battle_bg="sand", fly_name="Saltreach"),
        markers={
        "b": door("bureau", "bureau_hq"),
        "c": door("salt", "rusk_office"),
        "d": door("clinic", "saltreach_clinic"),
        "e": door("market", "saltreach_market"),
        "g": door("salt", "saltreach_house"),
        # rubble blocks the mine mouth until Rock Smash
        "x": {"tile": "cave_mouth", "to": ("salt_mine", "m"),
              "land": (1, 1, "down")},
        "n": sign("OLD SALT MINE - Velmire Salt Co.|DANGER: collapsed"
                  " workings. Entry by order of the Foreman only."),
        "q": sign("SALTREACH|Cordon Bureau Headquarters.|South: Glowcap"
                  " Wood. North: Brinewhite Flats (CLOSED)."),
        "y": npc("Penned Munna", "npc-munna", "pen_munna", facing="right"),
    }, objects=[
        # the twins guard the pen gate; Hale waits inside
        ("npc", 10, 14, {"display": "Officer Ada", "sprite": "npc-officer2",
                        "facing": "down", "script": "twins",
                        "visible_unless": "beat_twins"}),
        ("npc", 11, 15, {"display": "Officer Ebb", "sprite": "npc-officer",
                         "facing": "down", "script": "twins",
                         "visible_unless": "beat_twins"}),
        ("npc", 9, 11, {"display": "Capt. Hale", "sprite": "npc-hale",
                        "facing": "down", "script": "hale_pens",
                        "visible_unless": "beat_hale"}),
        # the barricade onto Brinewhite Flats
        ("npc", 15, 2, {"display": "Officer Crane", "sprite": "npc-officer",
                        "facing": "down", "script": "flats_guard",
                        "visible_unless": "flats_open"}),
        ("npc", 16, 2, {"display": "Officer Rook", "sprite": "npc-officer2",
                        "facing": "down", "script": "flats_guard",
                        "visible_unless": "flats_open"}),
        # the traveller who spars with you here (hero B)
        ("npc", 17, 9, {"display": "Tamsin", "sprite": "hero-tamsin",
                        "facing": "left", "script": "spar_saltreach",
                        "visible_if": "hero_wren"}),
        ("npc", 17, 9, {"display": "Ansel", "sprite": "hero-ansel",
                        "facing": "left", "script": "spar_saltreach",
                        "visible_if": "hero_tamsin"}),
        ("npc", 17, 9, {"display": "Wren", "sprite": "hero-wren",
                        "facing": "left", "script": "spar_saltreach",
                        "visible_if": "hero_ansel"}),
        ("trainer", 25, 13, {"display": "Saltworker Gus", "sprite": "npc-miner",
                             "facing": "left", "sight": 3,
                             "party": "sandslash:43|hippopotas:43",
                             "prize": 2700, "flag": "beat_gus",
                             "before": "Gus: Twenty years raking salt, and"
                             " now the Bureau's using my pans as a prison"
                             " yard. I'm in a mood!",
                             "after": "Gus: Ida's in the mine office if"
                             " you're after the old tunnels."}),
        ("npc", 26, 20, {"display": "Saltworker", "sprite": "npc-woman",
                         "facing": "down", "script": "saltreach_worker"}),
        ("npc", 5, 17, {"display": "Bureau Medic", "sprite": "npc-officer2",
                        "facing": "right", "script": "saltreach_medic"}),
    ]))


def saltreach_rooms(R):
    clinic(R, "saltreach_clinic", "saltreach", "d", "Nurse Halloran",
           "saltreach", "heal_saltreach")
    R.add(Map("saltreach_market", [
        "############",
        "#JJ..KK..JJ#",
        "#..........#",
        "#.CCC......#",
        "#.k.....P..#",
        "#....T.....#",
        "#..........#",
        "#....m.....#",
    ], room=True, ground="wood", props=props(music="town", heal="saltreach",
                                             battle_bg="indoor"),
        markers={"m": {"tile": "mat", "to": ("saltreach", "e")},
                 "k": npc("Clerk Ottilie", "npc-clerk", "shop_saltreach")}))
    R.add(Map("bureau_hq", [
        "################",
        "#KKY.KK.YKK..QP#",
        "#..............#",
        "#....CCCCCC....#",
        "#..............#",
        "#.T..........T.#",
        "#.H..........H.#",
        "#..............#",
        "#.!!........!!.#",
        "#.......m......#",
    ], room=True, ground="wood", wall="wall_stone",
        props=props(music="town", heal="saltreach", battle_bg="indoor"),
        markers={"m": {"tile": "mat", "to": ("saltreach", "b")}},
        objects=[
        ("npc", 8, 2, {"display": "Director Kade", "sprite": "npc-kade",
                       "facing": "down", "script": "kade"}),
        ("npc", 2, 4, {"display": "Officer", "sprite": "npc-officer",
                       "facing": "right", "script": "hq_officer"}),
        ("npc", 13, 4, {"display": "Archivist", "sprite": "npc-officer2",
                        "facing": "left", "script": "hq_archivist"}),
    ]))
    R.add(Map("rusk_office", [
        "##########",
        "#J!!Y.KK?#",
        "#........#",
        "#..TT....#",
        "#..H.....#",
        "#.....!?.#",
        "#...m....#",
    ], room=True, ground="wood", props=props(music="town", heal="saltreach",
                                             battle_bg="indoor"),
        markers={"m": {"tile": "mat", "to": ("saltreach", "c")}},
        objects=[("npc", 4, 2, {"display": "Foreman Rusk", "sprite": "npc-rusk",
                                "facing": "down", "script": "rusk"})]))
    R.add(Map("saltreach_house", [
        "##########",
        "#B.KKY..B#",
        "#E......E#",
        "#...T....#",
        "#..HTH...#",
        "#......P.#",
        "#..m.....#",
    ], room=True, ground="wood", props=props(music="town", heal="saltreach",
                                             battle_bg="indoor"),
        markers={"m": {"tile": "mat", "to": ("saltreach", "g")}},
        objects=[("npc", 5, 2, {"display": "Old Wenna", "sprite": "npc-oldwoman",
                                "facing": "down", "script": "old_wenna"})]))


# ── 6. The Old Salt Mine ─────────────────────────────────────────────

def salt_mine(R):
    R.add(Map("salt_mine", [
        "################################",
        "#####..........####....C...#####",
        "####...##..H.....##...k....#####",
        "###..####..H..##.......##...####",
        "##..#####..H..##..R....##.....##",
        "##..##.....H......R.####......##",
        "#...##..a..H...######.........##",
        "#...##.....M.....###.....###..##",
        "#.....##........b.....##.###..##",
        "##.....##############..##..##.##",
        "###.....######...######.....#.##",
        "####.....###..d....###...##...##",
        "####...........###.....####...##",
        "#####..##..........CC..#####..##",
        "######.##...####...c..######..##",
        "######.m#....##..............###",
        "################################",
    ], room=False, ground="cave", wall="wall_mine",
        props=props(music="route", heal="saltreach", battle_bg="cave",
                    cave_encounters=True, encounter_chance=12,
                    escape_point={"map": "saltreach", "tile": [2, 7]}),
        markers={
        "m": {"tile": "cave", "to": ("saltreach", "x"), "land": (-1, 0, "up")},
        "a": trainer("Miner Holt", "npc-miner", "boldore:46|excadrill:46",
                     "beat_holt",
                     "Holt: Choir's been carrying lanterns through here"
                     " for weeks. You one of 'em?",
                     "Holt: Not Choir, then. Mind the deep tunnel; it"
                     " floods at high tide.", facing="right", sight=3),
        "b": trainer("Miner Greet", "npc-miner2", "onix:46|golem:46|boldore:46",
                     "beat_greet",
                     "Greet: Foreman sent you? Prove it!",
                     "Greet: The ladder down's past the rails.",
                     facing="left", sight=4),
        "d": trainer("Acolyte Wick", "npc-choir2",
                     "lampent:46|duskull:45|dusclops:46", "beat_wick",
                     "Wick: Lanterns for the Sound. Brother Lute's"
                     " orders. You'll go no further!",
                     "Wick: Brother Lute is down the ladder. He won't"
                     " be as gentle.", facing="right", sight=4),
        "c": trainer("Acolyte Mere", "npc-choir", "banette:46|misdreavus:46",
                     "beat_mere",
                     "Mere: Can you hear it yet? Down here it's very"
                     " loud.", "Mere: Lute will stop you. He has to.",
                     facing="up", sight=4),
        "k": {"tile": "ladder", "to": ("salt_mine_deep", "u"),
              "land": (0, 1, "down")},
    }))
    m = R.maps["salt_mine"]
    m.extra.append(("sign", 22, 1, {"script": "mine_item_1"}))
    R.add(Map("salt_mine_deep", [
        "##############################",
        "#####.u.#####......###########",
        "####.....###...##...####.....#",
        "###...#.....R..##.....###....#",
        "##...###.........##....RR..e.#",
        "##..#####..~~~~...##.........#",
        "##..####..~~~~~~..####..######",
        "#..####..~~~~~~~~...###..#####",
        "#..##...~~~~~~~~~~...##...####",
        "#.....l...~~~~~~~.....#....###",
        "##...........~~~...a...##...##",
        "###..####..............##...##",
        "####..###...##..##.....#....##",
        "#####..CC..####.##..k.......##",
        "##############################",
    ], room=False, ground="cave", wall="wall_mine", water="flood",
        props=props(music="route", heal="saltreach", battle_bg="cave",
                    dark_cave=True, cave_encounters=True, encounter_chance=12,
                    escape_point={"map": "saltreach", "tile": [2, 7]}),
        markers={
        "u": {"tile": "ladder", "to": ("salt_mine", "k"), "land": (0, 1, "down")},
        "e": {"tile": "ladder", "to": ("lamplight_point", "x")},
        "l": sign("A memorial plaque, crusted with salt:|'BELLWATER. 112"
                  " souls. The sea took them on the night of the spring"
                  " tide.'|Someone has scratched underneath: 'THE COMPANY"
                  " BROKE THE DIKE TO SAVE ITS PANS. WE REMEMBER.'"),
        "a": trainer("Brother Lute", "npc-lute",
                     story.LUTE_PARTY, "beat_lute",
                     "Lute: I know who you are. The Sister wrote. You think"
                     " you're waking them up? You're dragging them back"
                     " into a world that drowned them!",
                     "Lute: ...Bellwater's chapel. The Deacon is there."
                     " Go and see what you'd be taking from us.",
                     facing="left", sight=5),
        "k": sign("A cache of unlit Choir lanterns, dozens of them, packed"
                  " in salt."),
    }))
    m = R.maps["salt_mine_deep"]
    m.extra.append(("sign", 7, 13, {"script": "mine_item_2"}))


# ── 7. Brinewhite Flats ──────────────────────────────────────────────

def brinewhite_flats(R):
    R.add(Map("brinewhite_flats", [
        "^^^^^^^^^^^^::^^^^^^^^^^^^^^",
        "^^.......,,.::,,..S.....^^^^",
        "^^.,,,...,,.::,,...,,,,...^^",
        "^^.,,,S.....::..S...,,,...^^",
        "^^VVVVVVVVV.::.VVVVVVVVVVV^^",
        "^^......,,,.::.....,,,....^^",
        "^^.S....,,,.::...a.,,,...S^^",
        "^^..,,,,....::...........^^^",
        "^^..,,,,.VVV::VVVVVVV....^^^",
        "^^.......,,,::....,,,.....^^",
        "^^...S...,,,::..S.,,,.....^^",
        "^^,,,..b....::............^^",
        "^^,,,..VVVVV::VVVVVVVV..S.^^",
        "^^.........,::::..,,,,....^^",
        "^^..S......,,.::..,,,,....^^",
        "^^..,,,,......::...c......^^",
        "^^..,,,,.....S::..........^^",
        "^^VVVVVVVVVVV.::.VVVVVVVVV^^",
        "^^......,,,,..::.....,,,..^^",
        "^^.S....,,,,..::..S..,,,..^^",
        "^^^^^^^^^^^^^^::^^^^^^^^^^^^",
    ], ground="salt", path="salt", tall="saltgrass", tree="cliff_salt",
        cliff="cliff_salt",
        props=props(heal="saltreach", weather="sun", battle_bg="sand",
                    encounter_chance=8),
        markers={
        "a": trainer("Officer Stroud", "npc-officer", "sandslash:47|krokorok:46",
                     "beat_stroud",
                     "Stroud: Flats are closed! ...How did you get up"
                     " here?", "Stroud: Kade's going to have my badge.",
                     facing="left", sight=4),
        "b": trainer("Salt Raker Moira", "npc-woman", "hippowdon:47|gligar:46",
                     "beat_moira",
                     "Moira: The Bureau closed my pans. I've nothing to do"
                     " but battle!",
                     "Moira: Lamplight's up the slope. Old Bram keeps the"
                     " light burning even now.", facing="right", sight=5),
        "c": trainer("Officer Fallow", "npc-officer2",
                     "vibrava:47|krokorok:47", "beat_fallow",
                     "Fallow: Halt! These flats are a quarantine zone!",
                     "Fallow: Fine. I didn't see you.", facing="left",
                     sight=4),
    }))


# ── 8. Lamplight Point ───────────────────────────────────────────────

def lamplight_point(R):
    R.add(Map("lamplight_point", [
        "TTTTTTTTTTTTTTTTTTT~~~~~~~~~~~",
        "TT..,,,,..........._~~~~~~~~~~",
        "TT.,,,,,..%%.....L.._~~~~Q~~~~",
        "TT..,,,...%%........_~~~~~~~~~",
        "TT........%%....*....._~~~~~~~",
        "TT..*.....%%...........~~~~~~~",
        "TT........%a.......*...=~~~~~~",
        "TT.........:...........=P~~~~~",
        "TT..%%%%...::::::::::::=~~~~~~",
        "TT..%%%%...:.......:...=~~~~~~",
        "TT..%%b%...:.......:...~~~Q~~~",
        "TT....:....:...%%%%:..._~~~~~~",
        "TT....:::::::..%%%%:..._~~~~~~",
        "TT..*......:...%%c%...._~~~~~~",
        "TT.........:.....:.....*_~~~~~",
        "TT..e......::::::::....._~~~~~",
        "TTx........:..........,,_~~~~~",
        "TT,,,,,....:.....*..,,,,_~~~~~",
        "TT,,,,,....:........,,,,_~~~~~",
        "TTTTTTTTTTT::TTTTTTTTTTTT~~~~~",
    ], ground="grass", path="dirt", tall="tall", tree="broadleaf",
        props=props(music="town", heal="lamplight", battle_bg="field",
                    fly_name="Lamplight Point"),
        markers={
        "a": both(door("lighthouse", "lighthouse"), {}),
        "b": door("cottage", "lamplight_clinic"),
        "c": door("inn", "bram_cottage"),
        "x": {"tile": "cave_mouth", "to": ("salt_mine_deep", "e"),
              "land": (1, 0, "right")},
        "e": trig("lamplight_arrive", "enter", unless="flats_open"),
    }, objects=[
        ("sign", 13, 6, {"dialog": "LAMPLIGHT POINT|'The light is kept.'"
                         "|East: Tidewrack Shore, by water only."}),
        ("npc", 21, 7, {"display": "Ilse's Friend", "sprite": "npc-girl",
                        "facing": "left", "script": "lamplight_girl"}),
        ("trainer", 18, 16, {"display": "Sailor Briggs", "sprite": "npc-sailor",
                             "facing": "left", "sight": 3,
                             "party": "pelipper:47|kingler:47|sharpedo:48",
                             "prize": 2880, "flag": "beat_briggs",
                             "before": "Briggs: Ferry's not running and"
                             " nobody's awake to sail with. Battle me!",
                             "after": "Briggs: Bram's punt's the only boat"
                             " left on this side."}),
        # the third traveller waits on the cliff path (hero C)
        ("npc", 14, 15, {"display": "Ansel", "sprite": "hero-ansel",
                         "facing": "down", "script": "spar_lamplight",
                         "visible_if": "hero_wren"}),
        ("npc", 14, 15, {"display": "Wren", "sprite": "hero-wren",
                         "facing": "down", "script": "spar_lamplight",
                         "visible_if": "hero_tamsin"}),
        ("npc", 14, 15, {"display": "Tamsin", "sprite": "hero-tamsin",
                         "facing": "down", "script": "spar_lamplight",
                         "visible_if": "hero_ansel"}),
        ("npc", 23, 7, {"display": "Bram's Punt", "sprite": "npc-none",
                        "facing": "down", "script": "bram_punt"}),
    ]))
    m = R.maps["lamplight_point"]
    # the lighthouse is two tiles wide and five tall: door on the left
    m.markers["a"] = {"bldg": "lighthouse", "to": ("lighthouse", "m")}


def lamplight_rooms(R):
    clinic(R, "lamplight_clinic", "lamplight_point", "b", "Nurse Coralie",
           "lamplight", "heal_lamplight")
    R.add(Map("lighthouse", [
        "          ",
        " ######## ",
        " #KF.uJ?# ",
        " #......# ",
        " #.TH...# ",
        " #...!..# ",
        " #..m...# ",
        "          ",
    ], room=True, ground="stone", wall="wall_stone",
        props=props(music="town", heal="lamplight", battle_bg="indoor"),
        markers={
        "m": {"tile": "mat", "to": ("lamplight_point", "a")},
        "u": {"tile": "stairs_up", "to": ("lighthouse_top", "d"),
              "land": (0, 1, "down")},
    }, objects=[("npc", 4, 3, {"display": "Bram Moreau", "sprite": "npc-bram",
                               "facing": "down", "script": "bram"})]))
    R.add(Map("lighthouse_top", [
        "          ",
        " ######## ",
        " #BY.dYK# ",
        " #E.....# ",
        " #..T...# ",
        " #O...P.# ",
        " ######## ",
        "          ",
    ], room=True, ground="wood", wall="wall_stone",
        props=props(music="town", heal="lamplight", battle_bg="indoor"),
        markers={"d": {"tile": "stairs_down", "to": ("lighthouse", "u"),
                       "land": (0, 1, "down")}},
        objects=[("npc", 6, 4, {"display": "Ilse", "sprite": "npc-ilse",
                                "facing": "down", "script": "ilse_gift",
                                "visible_if": "dawn"}),
                 ("sign", 4, 4, {"script": "ilse_drawings"}),
                 ("sign", 2, 3, {"dialog": "Ilse's bed. Made neatly, not"
                                 " slept in. A Musharna-shaped dent in the"
                                 " pillow."})]))
    R.add(Map("bram_cottage", [
        "##########",
        "#B.Y.KF..#",
        "#E.......#",
        "#..T...P.#",
        "#..H.....#",
        "#........#",
        "#..m.....#",
    ], room=True, ground="wood", props=props(music="town", heal="lamplight",
                                             battle_bg="indoor"),
        markers={"m": {"tile": "mat", "to": ("lamplight_point", "c")}},
        objects=[("npc", 5, 3, {"display": "Clerk Juno", "sprite": "npc-clerk",
                                "facing": "down", "script": "shop_lamplight"})]))


# ── 9. Tidewrack Shore ───────────────────────────────────────────────

def tidewrack(R):
    R.add(Map("tidewrack_shore", [
        "~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",
        "~~~~~Q~~~~~~~~~~~~~~~~~Q~~~~~~~~~~",
        "~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~~~...~~~~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~~.,,,.~~~~~d~~~~~~~...~~~~",
        "~~~~~~~~~.,,,..~~~~~~~~~~~..,,.~~~",
        "~~~~~~~~~~.a..~~~~~~~~~~~..,,,..~~",
        "~~~~~~~~~~~~~~~~~~~~~~~~~..J..K.~~",
        "~~~~~~~~~~~~~~~~Q~~~~~~~~...b...~~",
        "~~~~~~~~~~~~~~~~~~~~~~~~~.,,,,,.~~",
        "~~~~~~~...~~~~~~~~~~~~~~~..,,,..~~",
        "~~~~~~..,,.~~~~~~~~~~~~~~~..K...~~",
        "~~~~~...,,,..~~~~~~e~~~~~~~...~~~~",
        "~~~~~.,,..c..~~~~~~~~~~~~~~~~~~~~~",
        "~~~~~~......~~~~~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",
    ], ground="sand", path="sand", tall="beachgrass", tree="broadleaf",
        props=props(heal="lamplight", weather="rain", battle_bg="water",
                    encounter_chance=10),
        markers={
        "a": trainer("Beachcomber Sal", "npc-backpacker",
                     "gastrodon:47|crawdaunt:47", "beat_sal",
                     "Sal: Everything washes up here eventually. Even you!",
                     "Sal: Found a Choir lantern this morning. Still lit.",
                     facing="down", sight=3),
        "d": trainer("Swimmer Nell", "npc-swimmer",
                     "mantine:47|lumineon:47", "beat_nell",
                     "Nell: Swimming's the only thing that keeps me awake."
                     " Race you!", "Nell: The Sound's north. Don't go"
                     " under. There's houses down there.",
                     facing="down", sight=4),
        "e": trainer("Swimmer Ivan", "npc-swimmer2",
                     "tentacruel:48|wailmer:47", "beat_ivan",
                     "Ivan: Woah, a surfer! Battle!",
                     "Ivan: Bellwater's chapel is up the falls. Can't"
                     " climb 'em without gear.", facing="up", sight=4),
        "c": trainer("Fisher Drum", "npc-fisher", "octillery:47|seaking:47|qwilfish:47",
                     "beat_drum", "Drum: Shh! You'll scare the fish! ...Too"
                     " late. Battle!", "Drum: Try a Good Rod off the rocks"
                     " up north.", facing="right", sight=3),
        "b": npc("Capt. Hale", "npc-hale", "hale_tidewrack",
                 visible_if="met_bram"),
    }))


# ── 10. Bellwater Sound and the Drowned Chapel ───────────────────────

def bellwater(R):
    R.add(Map("bellwater_sound", [
        "^^^^^^^^^^^^^^%%%%%^^^^^^^^^^^",
        "^^^^^^^^^^^^^^%%%%%^^^^^^^^^^^",
        "^^^^^^^^^^^^^^%%c%%^^^^^^^^^^^",
        "^^^^^^^^^^^^^^..:..^^^^^^^^^^^",
        "^^^^^^^^^^^^^^^.:.^^^^^^^^^^^^",
        "~~~~~~~~~~~~^^^WWW^^^~~~~~~~~~",
        "~~~~~~~~~~~~^^^WWW^^^~~~~~~~~~",
        "~~~~~&~~~~~~~~~WWW~~~~~~~&~~~~",
        "~~~(++)~~~~~~~~~~~~~~~(+)~~~~~",
        "~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~~a~~~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~~~~~~&~~~~~~~&~~~~~~~~",
        "~~~~~~~~~~~~(++)~~~~(++)~~~~~~",
        "~&~~~~~~~~~~~~~~~~~~~~~~~b~~~~",
        "(+)~~~~~~~~~~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~&~~~~~~~~~~~~~~~&~~~~~",
        "~~~~~~~(+)~~~~~~~~~~~~~(++)~~~",
        "~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~~~~~d~~~~~~~~~~~~~~~~~",
        "~~~~~~~~~~~~~~~~~~&~~~~~~~~~~~",
        "~~~~&~~~~~~~~~~~~(+)~~~~~~&~~~",
        "~~~(+)~~~~~~~~~~~~~~~~~~~(+)~~",
        "~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~~~~~~...~~~~~~~~~~~~~~",
        "~~~~~~~~~~~~..C..~~~~~~~~~~~~~",
        "~~~~~~~~~~~..U.....~~~~~~~~~~~",
        "~~~~~~~~~~...........~~~~~~~~~",
        "~~~~~~~~~~...L...L...~~~~~~~~~",
        "~~~~~~~~~~..........~~~~~~~~~~",
        "~~~~~~~~~~~~~...~~~~~~~~~~~~~~",
        "~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",
    ], ground="sand", path="stone", water="sea", cliff="cliff",
        props=props(heal="bellwater", weather="rain", battle_bg="water",
                    encounter_chance=10, fly_name="Bellwater Sound"),
        markers={
        "c": door("chapel", "drowned_chapel"),
        "a": trainer("Choir Elder Faye", "npc-choir2",
                     "gothorita:48|lampent:48|mismagius:48", "beat_faye",
                     "Faye: Turn your boat around. Some of us came here to"
                     " sleep.", "Faye: ...My husband's down there. In the"
                     " dream, he isn't.", facing="down", sight=4),
        "b": trainer("Choir Elder Ansgar", "npc-choir",
                     "banette:48|cofagrigus:48|sableye:48", "beat_ansgar",
                     "Ansgar: The Deacon said you'd come. He said you'd be"
                     " kind. Kindness is cruel here.",
                     "Ansgar: Go on, then. Ring your alarm clock.",
                     facing="left", sight=4),
        "d": trainer("Bureau Diver Krill", "npc-swimmer2",
                     "lanturn:49|jellicent:48", "beat_krill",
                     "Krill: Survey team! We've got two days to map the"
                     " Sound before they open the sea-gates. Out of the"
                     " way!", "Krill: Two days. Then none of this"
                     " matters.", facing="right", sight=4),
    }, objects=[
        ("npc", 16, 28, {"display": "Medic Lorne", "sprite": "npc-officer2",
                         "facing": "down", "script": "heal_bellwater"}),
        ("npc", 12, 27, {"display": "Officer Sedge", "sprite": "npc-officer",
                         "facing": "right", "script": "tent_officer"}),
        ("sign", 16, 25, {"dialog": "BUREAU FIELD TENT - Bellwater Survey"
                          "|Flood-gate countdown chalked on a board: 2"}),
    ]))
    m = R.maps["bellwater_sound"]
    m.markers["_steeples"] = {(16, 0): "top"}
    R.add(Map("drowned_chapel", [
        "##################",
        "#SS.....uu.....SS#",
        "#................#",
        "#~~~~~~~..~~~~~~~#",
        "#=~~~~~~..~~~~~~=#",
        "#~~~==~~..~~==~~~#",
        "#~~~~~~~..~~~~~~~#",
        "#=~~a~~~..~~~b~~=#",
        "#~~~~~~~..~~~~~~~#",
        "#~~==~~~..~~~==~~#",
        "#~~~~~~~~~~~~~~~~#",
        "#~~~~~~~~~~~~~~~~#",
        "#=..~~~~~~~~~~..=#",
        "#................#",
        "#.......m........#",
    ], room=True, ground="stone", wall="wall_stone", water="flood",
        props=props(music="route", heal="bellwater", battle_bg="indoor",
                    cave_encounters=True, encounter_chance=14,
                    escape_point={"map": "bellwater_sound", "tile": [16, 4]}),
        markers={
        "m": {"tile": "mat", "to": ("bellwater_sound", "c")},
        "a": trainer("Choir Elder Brannoch", "npc-choir",
                     "dusknoir:50|chandelure:49", "beat_brannoch",
                     "Brannoch: You surfed across a drowned church to wake"
                     " people up. Do you hear yourself?",
                     "Brannoch: ...The Deacon's upstairs.", facing="right",
                     sight=4),
        "b": trainer("Choir Elder Isolde", "npc-choir2",
                     "gothitelle:50|froslass:49", "beat_isolde",
                     "Isolde: Sixty years ago, the water came in through"
                     " those doors. We were children. We remember.",
                     "Isolde: Pillow's a good girl. She only did what"
                     " Ilse asked.", facing="left", sight=4),
        "u": {"tile": "stairs_up", "to": ("belfry", "d"),
              "land": (0, 1, "down")},
    }))
    ch = R.maps["drowned_chapel"]
    ch.extra += [("sign", 2, 13, {"script": "chapel_item"}),
                 ("sign", 15, 13, {"dialog": "A hymn board. The numbers have"
                                   " been taken down and replaced with"
                                   " lantern hooks."})]
    R.add(Map("belfry", [
        "          ",
        " ######## ",
        " #SGG..S# ",
        " #.GG...# ",
        " #......# ",
        " #......# ",
        " #...d..# ",
        " ######## ",
        "          ",
    ], room=True, ground="stone", wall="wall_stone",
        props=props(music="title", heal="bellwater", battle_bg="indoor"),
        markers={"d": {"tile": "stairs_down", "to": ("drowned_chapel", "u"),
                       "land": (0, 1, "down")}},
        objects=[
        ("npc", 6, 4, {"display": "Deacon Aldous", "sprite": "npc-aldous",
                       "facing": "down", "script": "aldous",
                       "visible_unless": "beat_aldous"}),
        ("npc", 5, 2, {"display": "Ilse", "sprite": "npc-ilse",
                       "facing": "down", "script": "ilse",
                       "visible_unless": "dawn"}),
        ("npc", 6, 2, {"display": "Pillow", "sprite": "npc-pillow",
                       "facing": "down", "script": "pillow",
                       "visible_unless": "dawn"}),
        ("npc", 6, 3, {"display": "Deacon Aldous", "sprite": "npc-aldous",
                       "facing": "up", "script": "aldous_postgame",
                       "visible_if": "dawn"}),
    ]))
    # the belfry's stairs land the player beside the down-stairs
    b = R.maps["belfry"]
    b.markers["d"]["land"] = (0, -1, "up")


# ── characters ───────────────────────────────────────────────────────

SKIN = [(240, 206, 168), (222, 176, 138), (186, 132, 96), (130, 88, 62),
        (246, 214, 186)]


def make_sprites():
    C = V.character
    S = V.sleeper_sheet
    sheets = {
        # the three travellers
        "hero-wren": C(SKIN[0], (70, 46, 34), (236, 236, 240), (70, 74, 88),
                       coat=(120, 126, 138), coat_len="long",
                       cap=(244, 244, 246), cap_band=(196, 52, 56)),
        "hero-tamsin": C(SKIN[4], (176, 82, 40), (222, 210, 172), (88, 74, 58),
                         coat=(64, 108, 70), coat_len="short", braid=True,
                         shoe=(76, 60, 46)),
        "hero-ansel": C(SKIN[2], (34, 30, 38), (232, 230, 220), (60, 56, 70),
                        coat=(124, 86, 58), coat_len="long", glasses=True,
                        streak=True),
        # the Bureau
        "npc-officer": C(SKIN[1], (60, 44, 34), (220, 220, 224), (60, 62, 72),
                         coat=(112, 118, 130), coat_len="short",
                         cap=(96, 102, 116), cap_band=(40, 44, 56)),
        "npc-officer2": C(SKIN[3], (30, 26, 30), (220, 220, 224), (60, 62, 72),
                          coat=(112, 118, 130), coat_len="short", braid=True,
                          cap=(96, 102, 116), cap_band=(40, 44, 56)),
        "npc-hale": C(SKIN[0], (120, 100, 80), (220, 220, 224), (54, 56, 66),
                      coat=(92, 98, 110), coat_len="long",
                      cap=(80, 86, 98), cap_band=(214, 176, 70),
                      beard=(120, 100, 80)),
        "npc-kade": C(SKIN[4], (236, 236, 236), (40, 40, 48), (40, 40, 48),
                      coat=(44, 46, 58), coat_len="long", glasses=True),
        # the Lantern Choir
        "npc-choir": C(SKIN[1], (60, 50, 40), (60, 56, 70), (50, 46, 58),
                       coat=(70, 60, 96), coat_len="robe",
                       hood=(80, 70, 110), lantern=True),
        "npc-choir2": C(SKIN[3], (30, 26, 30), (60, 56, 70), (50, 46, 58),
                        coat=(86, 64, 94), coat_len="robe",
                        hood=(100, 76, 112), lantern=True),
        "npc-hesper": C(SKIN[4], (220, 200, 150), (230, 226, 236), (90, 80, 110),
                        coat=(200, 196, 214), coat_len="robe",
                        hood=(214, 210, 228), lantern=True),
        "npc-lute": C(SKIN[2], (40, 34, 30), (60, 56, 70), (50, 46, 58),
                      coat=(54, 50, 74), coat_len="robe", hood=(64, 58, 88),
                      lantern=True, beard=(40, 34, 30)),
        "npc-aldous": C(SKIN[0], (226, 226, 230), (60, 56, 70), (50, 46, 58),
                        coat=(40, 36, 58), coat_len="robe", lantern=True,
                        beard=(226, 226, 230), scarf=(176, 140, 60)),
        # Lamplight
        "npc-ilse": C(SKIN[4], (240, 214, 120), (250, 214, 70), (90, 110, 170),
                      coat=(246, 204, 60), coat_len="short",
                      hood=(246, 204, 60)),
        "npc-bram": C(SKIN[1], (230, 230, 230), (60, 70, 110), (50, 52, 66),
                      coat=(46, 60, 96), coat_len="long",
                      cap=(46, 60, 96), beard=(230, 230, 230)),
        # the delta's people
        "npc-brask": C(SKIN[2], (90, 70, 56), (230, 230, 230), (40, 44, 60),
                       coat=(40, 54, 90), coat_len="long",
                       cap=(40, 54, 90), cap_band=(214, 176, 70),
                       beard=(70, 56, 44)),
        "npc-mags": C(SKIN[0], (176, 176, 170), (120, 140, 90), (90, 80, 70),
                      apron=(220, 210, 176), hat=(110, 90, 60),
                      scarf=(170, 70, 70)),
        "npc-rusk": C(SKIN[3], (40, 30, 30), (150, 120, 90), (80, 70, 60),
                      helmet=True, bag=(150, 110, 70), braid=True),
        "npc-miner": C(SKIN[1], (60, 50, 40), (150, 120, 90), (80, 70, 60),
                       helmet=True, bag=(150, 110, 70), beard=(60, 50, 40)),
        "npc-miner2": C(SKIN[2], (30, 26, 30), (110, 100, 96), (70, 64, 60),
                        helmet=True),
        "npc-eel": C(SKIN[1], (200, 200, 196), (190, 170, 80), (70, 70, 90),
                     coat=(200, 170, 60), coat_len="long",
                     hat=(190, 160, 60), beard=(200, 200, 196)),
        "npc-guide": C(SKIN[1], (90, 60, 40), (120, 130, 80), (80, 70, 56),
                       coat=(90, 104, 60), coat_len="short", bag=(120, 90, 60),
                       hat=(80, 70, 50)),
        "npc-guide2": C(SKIN[4], (40, 30, 26), (120, 130, 80), (80, 70, 56),
                        coat=(100, 90, 60), coat_len="short", braid=True),
        "npc-scholar": C(SKIN[4], (110, 80, 50), (220, 220, 210), (80, 70, 100),
                         coat=(150, 140, 120), coat_len="long", glasses=True),
        "npc-scholar2": C(SKIN[3], (60, 40, 30), (190, 200, 170), (80, 70, 100),
                          coat=(210, 210, 200), coat_len="long", glasses=True),
        "npc-boy": C(SKIN[0], (180, 110, 50), (210, 90, 60), (70, 80, 120)),
        "npc-girl": C(SKIN[2], (40, 30, 26), (130, 180, 200), (60, 60, 90),
                      braid=True),
        "npc-woman": C(SKIN[1], (110, 70, 40), (170, 110, 140), (90, 70, 90),
                       apron=(230, 226, 210)),
        "npc-oldwoman": C(SKIN[0], (210, 210, 214), (140, 120, 150),
                          (90, 80, 100), scarf=(120, 90, 140)),
        "npc-man": C(SKIN[3], (30, 26, 26), (90, 120, 150), (60, 60, 70),
                     cap=(70, 80, 100)),
        "npc-oldman": C(SKIN[1], (200, 200, 200), (140, 110, 90), (80, 70, 60),
                        hat=(90, 70, 50), beard=(200, 200, 200)),
        "npc-sailor": C(SKIN[2], (60, 40, 30), (240, 240, 240), (40, 60, 110),
                        cap=(240, 240, 240), scarf=(60, 90, 160)),
        "npc-swimmer": C(SKIN[1], (220, 160, 60), (60, 150, 210), (60, 150, 210)),
        "npc-swimmer2": C(SKIN[3], (30, 26, 26), (40, 60, 90), (40, 60, 90),
                          cap=(40, 60, 90)),
        "npc-pip-awake": C(SKIN[4], (176, 82, 40), (90, 150, 90), (70, 80, 110)),
        # sleepers (always the same pose; facing doesn't matter)
        "npc-sleeper1": S(SKIN[0], (90, 60, 40), (120, 140, 180), (70, 70, 80),
                          blanket=(170, 90, 90)),
        "npc-sleeper2": S(SKIN[2], (30, 26, 26), (140, 110, 80), (70, 60, 50)),
        "npc-sleeper3": S(SKIN[1], (160, 90, 50), (170, 110, 140), (90, 70, 90),
                          blanket=(90, 120, 90)),
        "npc-sleeper4": S(SKIN[3], (200, 200, 200), (120, 90, 70), (70, 60, 50)),
        "npc-sleeper-officer": S(SKIN[0], (60, 44, 34), (112, 118, 130),
                                 (60, 62, 72)),
        "npc-pip": S(SKIN[4], (176, 82, 40), (90, 150, 90), (70, 80, 110),
                     blanket=(200, 180, 120)),
    }
    sheets["npc-pillow"] = _dream_mon()
    sheets["npc-munna"] = _dream_mon(small=True)
    sheets["npc-crate"] = _crate_sheet()
    sheets["npc-none"] = pygame.Surface((4 * 16, 4 * 24), pygame.SRCALPHA)
    for name, sheet in sheets.items():
        pygame.image.save(sheet, f"{OUT}/{name}.png")
    # the default player sheet is a stand-in for the prologue only: you
    # don't have a body until you choose who you are on the ferry
    pygame.image.save(pygame.Surface((4 * 16, 4 * 24), pygame.SRCALPHA),
                      f"{OUT}/player.png")
    pygame.image.save(sheets["npc-officer"], f"{OUT}/npc.png")
    import make_npc_sheets
    make_npc_sheets.main(OUT)


def _dream_mon(small=False):
    """A pink, floating dream-eater Pokemon seen from four sides (an
    original drawing, not a copy of any sprite)."""
    sheet = pygame.Surface((64, 96), pygame.SRCALPHA)
    body, belly = (232, 170, 200), (176, 120, 170)
    for r in range(4):
        for f in range(4):
            c = sheet.subsurface((f * 16, r * 24, 16, 24))
            bob = (0, 1, 2, 1)[f]
            rad = 4 if small else 6
            cy = 14 + bob
            pygame.draw.ellipse(c, (0, 0, 0, 60), (3, 20, 10, 3))
            pygame.draw.circle(c, V.OUTLINE, (8, cy), rad + 1)
            pygame.draw.circle(c, body, (8, cy), rad)
            pygame.draw.circle(c, belly, (8 + (2 if r == 3 else -2 if r == 2 else 0),
                                          cy + 2), max(2, rad - 3))
            if r != 1:
                ex = 8 + (2 if r == 3 else -2 if r == 2 else 0)
                c.fill(V.OUTLINE, (ex - 2, cy - 2, 1, 1))
                c.fill(V.OUTLINE, (ex + 1, cy - 2, 1, 1))
            # wisps of dream mist
            for i in range(3):
                x = 3 + i * 5 + (f % 2)
                c.set_at((x, cy - rad - 2 - (i + f) % 2), (246, 210, 236))
    return sheet


def _crate_sheet():
    sheet = pygame.Surface((64, 96), pygame.SRCALPHA)
    for r in range(4):
        for f in range(4):
            c = sheet.subsurface((f * 16, r * 24, 16, 24))
            pygame.draw.rect(c, V.OUTLINE, (1, 9, 14, 14))
            pygame.draw.rect(c, (176, 132, 82), (2, 10, 12, 12))
            for x in (4, 8, 12):
                c.fill((90, 60, 40), (x, 10, 1, 12))
            pygame.draw.circle(c, (232, 170, 200), (8, 16), 3)
    return sheet


# ── assembly ─────────────────────────────────────────────────────────

def build_region() -> Region:
    R = Region(OUT)
    for f in (marguerite, ferrows_landing, landing_rooms, causeway, mossgrave,
              mossgrave_rooms, glowcap_wood, saltreach, saltreach_rooms,
              salt_mine, brinewhite_flats, lamplight_point, lamplight_rooms,
              tidewrack, bellwater):
        f(R)
    # the seamless overworld: Landing -> Causeway -> Mossgrave -> Wood ->
    # Saltreach -> Flats -> Lamplight -> (east) Tidewrack -> (north) Sound
    R.connect("ferrows_landing", "north", "peatwater_causeway", 15, 16)
    R.connect("peatwater_causeway", "north", "mossgrave", 11, 13)
    R.connect("mossgrave", "north", "glowcap_wood", 13, 13)
    R.connect("glowcap_wood", "north", "saltreach", 16, 14)
    R.connect("saltreach", "north", "brinewhite_flats", 15, 14)
    R.connect("brinewhite_flats", "north", "lamplight_point", 12, 11)
    R.connect("lamplight_point", "east", "tidewrack_shore", 0, 3)
    R.connect("tidewrack_shore", "north", "bellwater_sound", 13, 13)
    return R


def main():
    pygame.init()
    os.makedirs(f"{OUT}/maps", exist_ok=True)
    R = build_region()
    # every seamless map shows its own scenery past an unconnected edge
    for name, key in (("ferrows_landing", ("water", "sea")),
                      ("peatwater_causeway", ("tile", "conifer", "peat")),
                      ("mossgrave", ("tile", "conifer", "moss")),
                      ("glowcap_wood", ("tile", "conifer", "moss")),
                      ("saltreach", ("tile", "cliff_salt", "salt")),
                      ("brinewhite_flats", ("tile", "cliff_salt", "salt")),
                      ("lamplight_point", ("water", "sea")),
                      ("tidewrack_shore", ("water", "sea")),
                      ("bellwater_sound", ("water", "sea"))):
        m = R.maps[name]
        if key[0] == "water":
            gid = R.gid(key, {"surf": True}, True)
        else:
            gid = R.gid(key, {"blocked": True})
        m.props["border"] = gid
    R.maps["marguerite"].props.pop("border", None)
    R.build()
    make_sprites()
    story.write(OUT, R)
    print(f"wrote {OUT}: {len(R.maps)} maps, {len(R.ts.keys)} tiles")


if __name__ == "__main__":
    main()
