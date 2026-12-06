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
        music="marguerite", weather="rain", battle_bg="water",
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
    # A harbour town climbing from the quay in three walled terraces;
    # the gate to the Causeway is at the top. Headland cliffs both sides.
    R.add(Map("ferrows_landing", [
        "TTTTTTTTTTTTTTX::XTTTTTTTTTTTTTT",
        "TTTTTTTTTTTTTTX::XTTTTTTTTTTTTTT",
        "TT@%%%%%.....L.11.L....%%%%%.@TT",
        "TT.%%%%%..n...k::......%%%%%*.TT",
        "TT.%%b%%.......::......%%c%%..TT",
        "TT*..:.........z:........:...*TT",
        "TT...:::::::::::::::::::::....TT",
        "TT..L....w....::..........L...TT",
        "TT.....*......::.......*......TT",
        "TT............//..............TT",
        "TT...........p.::.............TT",
        "TT..%%%%%......::....%%%%%....TT",
        "TT..%%%%%......::....%%%%%....TT",
        "TT..%%d%%......::....%%e%%....TT",
        "TT....:........::......:......TT",
        "TT..L.::::::::::::::::::.L....TT",
        "TT.........q...::...........*.TT",
        "TT.............//..........[..TT",
        "TT.............::..........:..TT",
        "TT.%%%%..%%%%..::....%%%%..:..TT",
        "TT.%%%%..%%%%..::....%%%%..:..TT",
        "TT.%f%%..%%g%..::....%h%%..:..TT",
        "TTJ.:.C.U..:.v.::.s...:....:L.TT",
        "TT.:::t::::::y::::::::::::::..TT",
        "TT.............[[.............TT",
        "~~Q~~~~~~~~~~~~=i~~~~~~~~~~Q~~~~",
        "~~~~~~~~~~~~~~~==P~~~~~~~Q~~~~~~",
    ], heights=["44" + "d" * 28 + "44"] * 10 + ["44" + "c" * 28 + "44"] * 8
        + ["44" + "b" * 28 + "44"] * 7 + ["0" * 32] * 2,
        ground="grass", path="cobble", water="sea", tree="conifer",
        props=props(music="ferrows_landing", weather="rain",
                    fly_name="Ferrow's Landing"),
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
        "q": sleeper("Fishwife", "npc-sleeper3",
                     "Zzz... Tide's in... ...hear it ringing?"),
        "h": door("thatch", "eel_shack"),
        "s": npc("Dockhand", "npc-man", "landing_dockhand", facing="left"),
        "t": dict(tile="@path", **npc("Lamplighter", "npc-oldman",
                                      "landing_lamplighter")),
        "i": both({"tile": "board_v"}, trig("arrive_landing", "autorun",
                                             unless="arrived")),
        # where scripts put the player: the gate bounce and the dawn quay
        "z": {"tile": "@path"},
        "y": {"tile": "@path"},
        "v": npc("Pip", "npc-pip-awake", "pip_dawn", facing="down",
                 visible_if="dawn"),
        "w": npc("Officer Hale", "npc-hale", "hale_postgame", facing="down",
                 visible_if="dawn"),
    }, objects=[
        ("trigger", 0, 26, {"script": "epilogue", "when": "autorun",
                            "unless_flag": "epilogue_done"}),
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
    ], room=True, ground="wood", props=props(music="market", battle_bg="indoor"),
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
        props=props(music="bureau", battle_bg="indoor"), markers={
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
    ], room=True, ground="wood", props=props(music="ferrows_landing", battle_bg="indoor"),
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
    ], room=True, ground="wood", props=props(music="ferrows_landing", battle_bg="indoor"),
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
    ], room=True, ground="wood", props=props(music="ferrows_landing", battle_bg="indoor"),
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
    ], room=True, ground="wood", props=props(music="ferrows_landing", battle_bg="indoor"),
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
        props=props(music="clinic", heal=heal, battle_bg="indoor"), markers={
        "m": {"tile": "mat", "to": (town, mk)},
    }, objects=[("npc", 5, 2, {"display": nurse, "sprite": "npc-nurse",
                               "facing": "down", "script": script}),
                ("sign", 7, 1, {"script": "clinic_pc"})]))


# ── 2. Peatwater Causeway ────────────────────────────────────────────

def causeway(R):
    # From the Landing's ridge road, stairs drop to a peat shore and the
    # boardwalks; banked peat islands rise out of the bog (wooden steps
    # up their faces), and a stone stair climbs the far bank to Mossgrave.
    left = [
        "TT~~~~~~~~~~==", "TT~~~O~~~~~~==", "TT~~~~~~~~~~==",
        "TT~I..,,..I~==", "TT~..,,,.d.~==", "TT~.,,,,..[-==",
        "TT~.,,,...I~==", "TT~I..,,...~==", "TT~........~==",
        "TT~~~~~~~~~~==", "TT~~O~~~~~~~==", "TT~~~~~~~~~~==",
    ]
    right = [
        "~~~~~~~~~~~~TT", "~~~~~O~~~~~~TT", "~~~~~~~~~~~~TT",
        "~~~~~~~~~O~~TT", "~~~~~~~~~~~~TT", "~~I..,,,..I~TT",
        "~~..,,,,,..~TT", "~~.,,,...c.~TT", "--[..,,,...~TT",
        "~~.,,,..I..~TT", "~~I........~TT", "~~.........~TT",
    ]
    bog = [a + b for a, b in zip(left, right)]
    hum = "110" + "1" * 12 + "2" * 7 + "111" + "0" + "11"
    isl = "110" + "1" * 22 + "0" + "11"
    R.add(Map("peatwater_causeway", [
        "TTTTTTTTTTTT::TTTTTTTTTTTTTT",
        "TTTT@.....,,uu,,....@TTTTTTT",
        "TTT@..,,,,..::..,,,,..@.TTTT",
        "TT@...,,,...::...,,,...I..TT",
        "TT..........//............TT",
        "TT.I..,,,...::...,,,..I...TT",
        "TT...,,,....::....,,,,....TT",
        "TT..........[[..........TTTT",
        *bog,
        "TT~~~~~~~~~~==~~~~~~~~O~~~TT",
        "TT~I........[[..........I~TT",
        "TT~..,,,....::....,,,....~TT",
        "TT~.,,,,f...::...k,,,,...~TT",
        "TT~.,,,.....::...*.......~TT",
        "TT~I.,,,....::..,.g.,....~TT",
        "TT~.,,,.....::.[......e..~TT",
        "TT~I..,,....::...........~TT",
        "TT~..,,,..n.::..,,,,.....~TT",
        "TT~..,,,....::..,,,,.....~TT",
        "TT~I........::..........I~TT",
        "TT~.........[[...........~TT",
        "TT~~~~~~~~~~==~~~~~~~~~~~~TT",
        "TT~~~~O~~~~~==------h-~~~~TT",
        "TT~~~~~~~~~~==~~~~~~~~~O~~TT",
        "TTI.........[[...........ITT",
        "TT..,,,.....::......,,,...TT",
        "TT@@........//..........@@TT",
        "TT@.,,,.....::.....,,,..@.TT",
        "TT..,,,..I..::..I..,,,....TT",
        "TTTT........::........TTTTTT",
        "TTTTTTTTTTTT::TTTTTTTTTTTTTT",
    ], heights=["2" * 28] * 5 + ["1" * 28] * 3
        + ["11" + "0" * 24 + "11"] * 3
        + ["110" + "1" * 8 + "0" * 15 + "11"] * 2
        + ["110" + "1" * 8 + "00000" + "1" * 9 + "0" + "11"] * 4
        + ["110" + "0" * 8 + "00000" + "1" * 9 + "0" + "11"] * 3
        + ["11" + "0" * 24 + "11"]
        + [isl] * 3 + [hum] * 4 + [isl] * 4
        + ["11" + "0" * 24 + "11"] * 3
        + ["1" * 28] * 2 + ["3" * 28] * 5,
        ground="peat", path="dirt", water="bog", tall="sedge", tree="conifer",
        rock="earth", crag="crag_earth",
        props=props(music="peatwater_causeway", weather="rain",
                    battle_bg="forest", encounter_chance=8, fly_name=""),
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
                     facing="right", sight=3),
        "e": trainer("Bog Guide Oona", "npc-guide2",
                     "lombre:41|ludicolo:43", "beat_oona",
                     "Oona: Another one through the cordon? The bog's not"
                     " a road, it's a mouth!",
                     "Oona: Mossgrave's past the cattails. Mind the"
                     " singing.", facing="down", sight=4),
        "g": trainer("Birdwatcher Lark", "npc-lass",
                     "noctowl:41|swellow:41|murkrow:41", "beat_lark",
                     "Lark: Noctowl don't sleep at night, did you know?"
                     " Neither do I now!",
                     "Lark: Saw lanterns over the water last night. Moving"
                     " north. Humming.", facing="down", sight=3),
        "h": dict(tile="board_h", **trainer("Officer Dane", "npc-officer2",
                     "primeape:42|electabuzz:42", "beat_dane",
                     "Dane: Halt! Bureau checkpoint. Vital Spirit means"
                     " we don't nod off. It also means we don't back down!",
                     "Dane: Fine, fine. If you see the Choir, report it.",
                     facing="left", sight=2)),
        "k": sleeper("Officer Moll", "npc-sleeper-officer",
                     "A Bureau officer, asleep at his post. His Pokemon"
                     " is asleep too. Its ability was supposed to be"
                     " Insomnia.|...the bell... it's my turn on the bell..."),
        "n": sign("PEATWATER CAUSEWAY|North: Mossgrave. South: Ferrow's"
                  " Landing.|Keep to the boards."),
        "u": dict(tile="@path", **trig("causeway_lanterns", "step",
                                       time="night,evening")),
    }))


# ── 3. Mossgrave ─────────────────────────────────────────────────────

def mossgrave(R):
    # A village on three mossy terraces: the chapel crowns the top one,
    # walled by old stone; glowcaps light the stairs between them.
    R.add(Map("mossgrave", [
        "TTTTTTTTTTTTTT::TTTTTTTTTTTTTT",
        "TTTTTTTTTTTTTTBBTTTTTTTTTTTTTT",
        "TT@GG.........aG......@GG@TTTT",
        "TT@%%%%%%.....::.....A..G...TT",
        "TT.%%%%%%..L..::.....%%%%.G.TT",
        "TT.%%%%%%.....::.....%%%%...TT",
        "TT.%%%c%%.....::..r..%%b%...TT",
        "TT*...::::::::::::::::::.*..TT",
        "TT............//............TT",
        "TT.G..........::.........G..TT",
        "TT.%%%%%..'...::....%%%%..A.TT",
        "TT.%%%%%..Yk..::....%%%%....TT",
        "TT.%%d%%......::....%%e%.G..TT",
        "TT...:..n.....::......:.....TT",
        "TT*..::::::::::::::::::..*..TT",
        "TT............//............TT",
        "TT.G..........::......G.....TT",
        "TT..A.Gs......::............TT",
        "TT.G..........::.......v..G.TT",
        "TT..L.........::.........L..TT",
        "TTG@..'.......::.......'..@GTT",
        "TTT@G.........::........G@TTTT",
        "TTTTT@........::.......@TTTTTT",
        "TTTTTTTTTTTTTT::TTTTTTTTTTTTTT",
    ], heights=["44" + "e" * 26 + "44"] * 9 + ["44" + "d" * 26 + "44"] * 7
        + ["2" * 30] * 8,
        ground="moss", path="dirt", tree="conifer", deco="small_caps",
        rock="mossrock", crag="crag_moss",
        props=props(music="mossgrave", heal="mossgrave", battle_bg="forest",
                    fly_name="Mossgrave"),
        markers={
        "c": door("chapel", "mossgrave_chapel"),
        "b": door("thatch", "thorne_house"),
        "d": door("clinic", "mossgrave_clinic"),
        "e": door("cottage", "mossgrave_house"),
        "s": sleeper("Woodcutter", "npc-sleeper4",
                     "Asleep against a glowcap, axe across his knees."
                     "|...hush... it's nearly ringing..."),
        "k": npc("Bertie", "npc-boy", "headbutt_boy", facing="left"),
        "n": sign("MOSSGRAVE|'Where the wood keeps its own light.'|North:"
                  " Glowcap Wood. South: Peatwater Causeway."),
        "a": npc("Choir Acolyte", "npc-choir", "mossgrave_gate",
                 visible_unless="beat_hesper"),
        "r": {"trainer": {"display": "Acolyte Rue", "sprite": "npc-choir2",
                          "facing": "left", "sight": 3,
                          "party": "dusclops:41|munna:40", "prize": 2580,
                          "flag": "beat_rue",
                          "before": "Rue: Shh. Don't you hear it? You will.",
                          "after": "Rue: The Sister will sing you home.",
                          "music": "battle_choir"}},
        "v": npc("Villager", "npc-woman", "mossgrave_villager_dawn",
                 visible_if="dawn"),
    }))
    m = R.maps["mossgrave"]
    cx, cy = m.at("c")
    m.markers["_steeples"] = {(cx, cy - 5): "top", (cx, cy - 4): "body"}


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
        props=props(music="chapel", heal="mossgrave", battle_bg="indoor"),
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
    ], room=True, ground="wood", props=props(music="mossgrave", heal="mossgrave",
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
    ], room=True, ground="wood", props=props(music="mossgrave", heal="mossgrave",
                                             battle_bg="indoor"),
        markers={"m": {"tile": "mat", "to": ("mossgrave", "e")}},
        objects=[("npc", 1, 3, {"display": "Mrs. Aster", "sprite": "npc-woman",
                                "facing": "right", "script": "mrs_aster"})]))


# ── 4. Glowcap Wood ──────────────────────────────────────────────────

def glowcap_wood(R):
    # The wood climbs: a mossy step up from Mossgrave, then a long ridge
    # of old stone the Bureau has claimed for its crates. A drop on the
    # west side is a one-way shortcut back down.
    R.add(Map("glowcap_wood", [
        "TTTTTTTTTTTTTTT::TTTTTTTTTTTTT",
        "TTTG@.....,,,,.::...,,,,G@TTTT",
        "TTG...@...,,,,.::...,,,,..GTTT",
        "TT..A.@........::........,,,TT",
        "TT,,..@@@@@@...::...@@@@@@..TT",
        "TT,,,..Y.......::......Y...ATT",
        "TTG,,,.....a...::.....GGG...TT",
        "TTTG..E..,,,,..::.....TTTT..TT",
        "TT..,,,,,......::.c...TT...,TT",
        "TT..,,,........::...........TT",
        "TT,,,@.........//.......@,..TT",
        "TT,,,...CC.'...::...d....,,.TT",
        "TT.,,..f.C...'.::...........TT",
        "TT,,,..........::.....A.....TT",
        "TTTTB..........::...........TT",
        "TT,,...........//...........TT",
        "TT,,,.....Y....::...Y......,TT",
        "TTG...,,,..b...::...,,,,..GTTT",
        "TT..A.,,,,.....::...,,,,....TT",
        "TTE..,,,......e::...........TT",
        "TT.,,,.........::........G..TT",
        "TT..VVV........//...........TT",
        "TT..,,,........::.....,,,,..TT",
        "TTG.,,,,..Y....::....,,,,.G.TT",
        "TTTG...........::..........TTT",
        "TTTT...'.......::...'......TTT",
        "TTTTT,,,.Y.....::.....,,,TTTTT",
        "TTTTTG,,.......::.......GTTTTT",
        "TTTTTTT........::......TTTTTTT",
        "TTTTTTTTTTTTTTT::TTTTTTTTTTTTT",
    ], heights=["5" * 30] * 10 + ["55555" + "6" * 20 + "55555"] * 6
        + ["5" * 30] * 6 + ["4" * 30] * 8,
        ground="moss", path="moss", tall="glowgrass", tree="conifer",
        deco="small_caps", rock="mossrock", crag="crag_moss",
        props=props(music="glowcap_wood", heal="mossgrave", battle_bg="forest",
                    encounter_chance=8),
        markers={
        "d": trainer("Officer Vey", "npc-officer", "vigoroth:44|delibird:43",
                     "beat_vey",
                     "Vey: These crates are Bureau property. So's this"
                     " road!", "Vey: Just doing what Saltreach tells us.",
                     facing="left", sight=4, music="battle_bureau"),
        "c": trainer("Mycologist Wen", "npc-scholar2",
                     "amoonguss:44|breloom:43|parasect:43", "beat_wen",
                     "Wen: The caps have been glowing brighter since the"
                     " Quiet. Help me test a theory!",
                     "Wen: Spores aren't the cause. I checked. I wish they"
                     " were; spores I understand.", facing="left", sight=3),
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
                     " bell.", facing="right", sight=4, music="battle_choir"),
        "e": trainer("Officer Tamm", "npc-officer2",
                     "electabuzz:44|magmar:44", "beat_tamm",
                     "Tamm: Another Munna-hugger? Saltreach is that way,"
                     " but you'll go through me!",
                     "Tamm: Director Kade'll sort you out.", facing="right",
                     sight=2, music="battle_bureau"),
        "f": npc("Crated Munna", "npc-crate", "munna_crate"),
    }))


# ── 5. Saltreach ─────────────────────────────────────────────────────

def saltreach(R):
    # Saltreach is cut into the white cliffs: the Bureau's headquarters
    # glowers from a high walled terrace, the salt pans (and the pens)
    # sit in the basin below, and the only road north squeezes between
    # two crags where the Bureau keeps its barricade.
    R.add(Map("saltreach", [
        "$$$$$$$$$$$$$$$X::X$$$$$$$$$$$$$$$",
        "$$$$$$$$$$$$$$$X::X$$$$$$$$$$$$$$$",
        "$$$$$$$$$$$$$$$$oq$$$$$$$$$$$$$$$$",
        "$$" "S.........L" "." ".." "::" "..S......L...." "$$",
        "$$" ".." "%%%%%%%" ".." "." ".." "::" "..." "%%%%%" "......" "$$",
        "$$" "L." "%%%%%%%" ".." "." ".." "::" "..." "%%%%%" "...S.." "$$",
        "$$" ".." "%%%%%%%" ".." "/" ".." "::" "..." "%%c%%" "......" "$$",
        "$$" ".." "%%%b%%%" ".." "." ".." "::" ".....:........" "$$",
        "$$" ".....:....." "." ".." "//" "......" "..w....." "$$",
        "$$" "...m......." "." "..::......" "........" "$$",
        "$$" "..........." "." "..::......" "/.%%%%%." "$$",
        "$$" "..........." "." "..::FFFFFF" "..%%%%%." "$$",
        "$$" "$x$........." "..::F...yF" "..%%d%%." "$$",
        "$$" "SRS..n......" "..::F.h..F" "....:..." "$$",
        "$$" "..%%%%...S.." "..::F....F" "....:.k." "$$",
        "$$" "..%%%%......" "..::F....F" "..%%%%%." "$$",
        "$$" "..%g%%..CCU." "..::FFaFFF" "..%%%%%." "$$",
        "$$" "...:....L..." "..::...j.." "..%%e%%." "$$",
        "$$" "...:::::::::" "::::::::::" "/...:..." "$$",
        "$$" "S....S...L.." "..::......" "....:.u." "$$",
        "$$" "S.....L......." "//" "......" "........" "$$",
        "$$" "...S.........." "::" ".z...." "...S...." "$$",
        "$$$$$" "..........." "::" "........." "$$$$$$$",
        "$$$$$$$" "........." "::" "......." "$$$$$$$$$",
        "$$$$$$$$$$" "......" "::" "...." "$$$$$$$$$$$$",
        "$$$$$$$$$$$$$$$$::$$$$$$$$$$$$$$$$",
    ], heights=["6" * 14 + "5" * 20] * 3
        + ["66" + "g" * 12 + "5" * 10 + "f" * 8 + "55"] * 6
        + ["66" + "g" * 12 + "4" * 10 + "f" * 8 + "55"] * 3
        + ["4" * 24 + "f" * 8 + "55"] * 8 + ["5" * 34] * 6,
        ground="salt", path="cobble", tree="crag_salt", deco="flowers_w",
        rock="salt", crag="crag_salt",
        props=props(music="saltreach", heal="saltreach", weather="sun",
                    battle_bg="sand", fly_name="Saltreach"),
        markers={
        "b": door("bureau", "bureau_hq"),
        "c": door("salt", "rusk_office"),
        "d": door("clinic", "saltreach_clinic"),
        "e": door("market", "saltreach_market"),
        "g": door("salt", "saltreach_house"),
        # rubble blocks the mine mouth (at the cliff's foot) until Rock Smash
        "x": {"tile": "cave_mouth", "to": ("salt_mine", "m"),
              "land": (0, 2, "down")},
        "n": sign("OLD SALT MINE - Velmire Salt Co.|DANGER: collapsed"
                  " workings. Entry by order of the Foreman only."),
        "w": sign("SALTREACH|Cordon Bureau Headquarters.|South: Glowcap"
                  " Wood. North: Brinewhite Flats (CLOSED)."),
        "y": npc("Penned Munna", "npc-munna", "pen_munna", facing="right"),
        # the twins guard the pen gate; Hale waits inside
        "a": npc("Officer Ada", "npc-officer2", "twins",
                 visible_unless="beat_twins"),
        "j": npc("Officer Ebb", "npc-officer", "twins",
                 visible_unless="beat_twins"),
        "h": npc("Capt. Hale", "npc-hale", "hale_pens",
                 visible_unless="beat_hale"),
        # the barricade onto Brinewhite Flats
        "o": npc("Officer Crane", "npc-officer", "flats_guard",
                 visible_unless="flats_open"),
        "q": npc("Officer Rook", "npc-officer2", "flats_guard",
                 visible_unless="flats_open"),
        # the traveller who spars with you here (hero B)
        "z": {"also": [
            ("npc", {"display": "Tamsin", "sprite": "hero-tamsin",
                     "facing": "left", "script": "spar_saltreach",
                     "visible_if": "hero_wren"}),
            ("npc", {"display": "Ansel", "sprite": "hero-ansel",
                     "facing": "left", "script": "spar_saltreach",
                     "visible_if": "hero_tamsin"}),
            ("npc", {"display": "Wren", "sprite": "hero-wren",
                     "facing": "left", "script": "spar_saltreach",
                     "visible_if": "hero_ansel"})]},
        "k": {"trainer": {"display": "Saltworker Gus", "sprite": "npc-miner",
                          "facing": "left", "sight": 3,
                          "party": "sandslash:43|hippopotas:43",
                          "prize": 2700, "flag": "beat_gus",
                          "before": "Gus: Twenty years raking salt, and"
                          " now the Bureau's using my pans as a prison"
                          " yard. I'm in a mood!",
                          "after": "Gus: Ida's in the mine office if"
                          " you're after the old tunnels."}},
        "u": npc("Saltworker", "npc-woman", "saltreach_worker"),
        "m": npc("Bureau Medic", "npc-officer2", "saltreach_medic",
                 facing="right"),
    }))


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
    ], room=True, ground="wood", props=props(music="market", heal="saltreach",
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
        props=props(music="bureau", heal="saltreach", battle_bg="indoor"),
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
    ], room=True, ground="wood", props=props(music="saltreach", heal="saltreach",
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
    ], room=True, ground="wood", props=props(music="saltreach", heal="saltreach",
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
        props=props(music="salt_mine", heal="saltreach", battle_bg="cave",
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
                     " be as gentle.", facing="right", sight=4,
                     music="battle_choir"),
        "c": trainer("Acolyte Mere", "npc-choir", "banette:46|misdreavus:46",
                     "beat_mere",
                     "Mere: Can you hear it yet? Down here it's very"
                     " loud.", "Mere: Lute will stop you. He has to.",
                     facing="up", sight=4, music="battle_choir"),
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
        props=props(music="salt_mine_deep", heal="saltreach", battle_bg="cave",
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
                     facing="left", sight=5, music="battle_boss_medium"),
        "k": sign("A cache of unlit Choir lanterns, dozens of them, packed"
                  " in salt."),
    }))
    m = R.maps["salt_mine_deep"]
    m.extra.append(("sign", 7, 13, {"script": "mine_item_2"}))


# ── 7. Brinewhite Flats ──────────────────────────────────────────────

def brinewhite_flats(R):
    # Salt terraces stepping down from Lamplight to Saltreach: hop down
    # the kerbs, climb back by the stairs.
    R.add(Map("brinewhite_flats", [
        "$$$$$$$$$$$$$::$$$$$$$$$$$$$$$",
        "$$.......,,..::..,,,....S..$$$",
        "$$.,,,...S...::...,,,,......$$",
        "$$.,,,.......::.......,,,...$$",
        "$$...S.......::...a.........$$",
        "$$..,,,,.....::........,,,..$$",
        "$$VVVVVVVVVV.//VVVVVVVVVVVVV$$",
        "$$.....,,,...::...S...,,,..$$$",
        "$$.S...,,,...::.........,,.$$$",
        "$$..,,,,b....::........S...$$$",
        "$$..,,,,.....::...,,,,....S$$$",
        "$$...........::...,,,,......$$",
        "$$VVVVVVVVVV.//.VVVVVVVVVVVV$$",
        "$$.,,,.......::........S...$$$",
        "$$.,,,..S....::...c........$$$",
        "$$..,,,,.....::.....,,,,....$$",
        "$$..,,,,.....::.....,,,,...S$$",
        "$$S..........::.............$$",
        "$$VVVVVVVVVVV//VVVVVVVVVVVVV$$",
        "$$......,,,,.::.....,,,,....$$",
        "$$.S....,,,,.::..S..,,,,....$$",
        "$$...........::..........S..$$",
        "$$$..........::...........$$$$",
        "$$$$$........::........$$$$$$$",
        "$$$$$$$$.....::.....$$$$$$$$$$",
        "$$$$$$$$$$$$$::$$$$$$$$$$$$$$$",
    ], heights=["8" * 30] * 7 + ["7" * 30] * 6 + ["6" * 30] * 6
        + ["5" * 30] * 7,
        ground="salt", path="salt", tall="saltgrass", tree="crag_salt",
        rock="salt", crag="crag_salt",
        props=props(music="brinewhite_flats", heal="saltreach", weather="sun",
                    battle_bg="sand", encounter_chance=8),
        markers={
        "a": trainer("Officer Stroud", "npc-officer", "sandslash:47|krokorok:46",
                     "beat_stroud",
                     "Stroud: Flats are closed! ...How did you get up"
                     " here?", "Stroud: Kade's going to have my badge.",
                     facing="left", sight=4, music="battle_bureau"),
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
                     sight=4, music="battle_bureau"),
    }))


# ── 8. Lamplight Point ───────────────────────────────────────────────

def lamplight_point(R):
    # The headland: the lighthouse on its crown, the village on a walled
    # terrace below, and a long wooden stair down the sea cliff to Bram's
    # jetty. The mine tunnel opens at the foot of the terrace wall.
    town = "99" + "j" * 14 + "9" * 8 + "0" * 8
    R.add(Map("lamplight_point", [
        "TTTTTTTTTTTTTTTTTTTTTT$$~~~~~~~~",
        "TT..,,,,...%%.....L....$~~~Q~~~~",
        "TT.,,,,,...%%..........$~~~~~~~~",
        "TT..,,,....%%....*.....$~~~~~~~~",
        "TT.........%%.l........$~~~~~~~~",
        "TT..*......%a....n.....$~~~~Q~~~",
        "TT..........::.........$~~~~~~~~",
        "TT..........//.........$~~~~~~~~",
        "TT..L.......::.......L.$~~~~~~~~",
        "TT..%%%%%...::...%%%%%.$~~~~~~~~",
        "TT..%%%%%...::...%%%%%.$~~~~~~~~",
        "TT..%%b%%...::...%%c%%.$~~~~~~~~",
        "TT....:.....::.....:...$~~~~~~~~",
        "TT.*..::::::::::::::..*$~~~~~~~~",
        "TT........v.::......[[.$~~~~~~~~",
        "TT..........//......[[.$~~~~~~~~",
        "TT.x........::......::..~~~~~~~~",
        "TT..e.,,,...::...k..::..~~~~~~~~",
        "TT.,,,,,....::..C...::U.~~~~~~~~",
        "TT.,,,,,....::......[[..~~~Q~~~~",
        "TT..*.......::......==~~~~~~~~~~",
        "TT..........::......=pP~~~~~~~~~",
        "TT,,,,......::..~~~~~~~~~~Q~~~~~",
        "TT,,,,,.....::..~~~~~~~~~~~~~~~~",
        "TTTTTT......::..~~~~~~~~~~~~~~~~",
        "TTTTTTTTTTTT::TT~~~~~~~~~~~~~~~~",
    ], heights=["A" * 24 + "0" * 8] * 8 + [town] * 8
        + ["8" * 16 + "b" * 8 + "0" * 8] * 4 + ["8" * 16 + "0" * 16] * 6,
        ground="grass", path="dirt", tall="tall", tree="broadleaf",
        rock="granite", crag="crag",
        props=props(music="lamplight_point", heal="lamplight",
                    battle_bg="field", fly_name="Lamplight Point"),
        markers={
        "a": {"bldg": "lighthouse", "to": ("lighthouse", "m")},
        "b": door("cottage", "lamplight_clinic"),
        "c": door("inn", "bram_cottage"),
        "x": {"tile": "cave_mouth", "to": ("salt_mine_deep", "e"),
              "land": (1, 0, "right")},
        "e": trig("lamplight_arrive", "enter", unless="flats_open"),
        "n": sign("LAMPLIGHT POINT|'The light is kept.'|East: Tidewrack"
                  " Shore, by water only."),
        "l": npc("Ilse's Friend", "npc-girl", "lamplight_girl",
                 facing="left"),
        "k": {"trainer": {"display": "Sailor Briggs", "sprite": "npc-sailor",
                          "facing": "right", "sight": 3,
                          "party": "pelipper:47|kingler:47|sharpedo:48",
                          "prize": 2880, "flag": "beat_briggs",
                          "before": "Briggs: Ferry's not running and"
                          " nobody's awake to sail with. Battle me!",
                          "after": "Briggs: Bram's punt's the only boat"
                          " left on this side."}},
        # the third traveller waits by the stair (hero C)
        "v": {"also": [
            ("npc", {"display": "Ansel", "sprite": "hero-ansel",
                     "facing": "down", "script": "spar_lamplight",
                     "visible_if": "hero_wren"}),
            ("npc", {"display": "Wren", "sprite": "hero-wren",
                     "facing": "down", "script": "spar_lamplight",
                     "visible_if": "hero_tamsin"}),
            ("npc", {"display": "Tamsin", "sprite": "hero-tamsin",
                     "facing": "down", "script": "spar_lamplight",
                     "visible_if": "hero_ansel"})]},
        "p": dict(tile="board_v", **npc("Bram's Punt", "npc-none",
                                        "bram_punt")),
    }))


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
        props=props(music="lighthouse", heal="lamplight", battle_bg="indoor"),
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
        props=props(music="lighthouse", heal="lamplight", battle_bg="indoor"),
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
    ], room=True, ground="wood", props=props(music="market", heal="lamplight",
                                             battle_bg="indoor"),
        markers={"m": {"tile": "mat", "to": ("lamplight_point", "c")}},
        objects=[("npc", 5, 3, {"display": "Clerk Juno", "sprite": "npc-clerk",
                                "facing": "down", "script": "shop_lamplight"})]))


# ── 9. Tidewrack Shore ───────────────────────────────────────────────

def tidewrack(R):
    # Open water with sandbars and sea stacks between Lamplight and the
    # Sound; Hale camps on the eastern bar.
    R.add(Map("tidewrack_shore", [
        "~" * 36,
        "~~~~~Q~~~~~~~~~~~~~~~~~~~Q~~~~~~~~~~",
        "~~~~~~~~~~~~~~~~~~d~~~~~~~~~~~~~~~~~",
        "~~~~~~~~~...~~~~~~~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~.,$$..~~~~~~~~~~~~~...~~~~~~",
        "~~~~~~~~.,$$,..~~~~~~~~~~~..,,.~~~~~",
        "~~~~~~~~..,,.a.~~~~~~~~~~..,,,..~~~~",
        "~~~~~~~~~.....~~~~~~~~~~..J..K..~~~~",
        "~~~~~~~~~~~~~~~~Q~~~~~~~...b..$$~~~~",
        "~~~~~~~~~~~~~~~~~~~~~~~~.,,,,.$$~~~~",
        "~~~~~~~...~~~~~~~~~~~~~~..,,,..~~~~~",
        "~~~~~~..,,.~~~~~~~~~~~~~~..K...~~~~~",
        "~~~~~...,,,..~~~~~~e~~~~~~~...~~~~~~",
        "~~~~~.,,..c..~~~~~~~~~~~~~~~~~~~~~~~",
        "~~~~~~......~~~~~~~~~~~~~~~~~~Q~~~~~",
        "~~~~~~~~~~~~~~~~~~~~~$$~~~~~~~~~~~~~",
        "~~~~~~~~~~~~~~~~~~~~~$$~~~~~~~~~~~~~",
        "~" * 36,
    ], heights=["0" * 36] * 4
        + ["0" * 10 + "22" + "0" * 24] * 2
        + ["0" * 36] * 2
        + ["0" * 30 + "22" + "0" * 4] * 2
        + ["0" * 36] * 5
        + ["0" * 21 + "22" + "0" * 13] * 2 + ["0" * 36],
        ground="sand", path="sand", tall="beachgrass", tree="broadleaf",
        rock="basalt", crag="crag",
        props=props(music="tidewrack_shore", heal="lamplight", weather="rain",
                    battle_bg="water", encounter_chance=10),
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
    # The drowned village, and above it the black sea cliff the chapel
    # stands on: the only way up is the falls.
    sound = [
        "$$$$$$$$$$$$$$%%%%%$$$$$$$$$$$",
        "$$$$$$$$$$$$$$%%%%%$$$$$$$$$$$",
        "$$$$$$$$$$$$$$%%c%%$$$$$$$$$$$",
        "$$$$$$$$$$$$$$..:..$$$$$$$$$$$",
        "$$$$$$$$$$$$$$.~~~.$$$$$$$$$$$",
        "$$$$$$$$$$$$$$$WWW$$$$$$$$$$$$",
        "~~~~~~~~~~~~$$$WWW$$$~~~~~~~~~",
        "~~~~~&~~~~~~$$$WWW$$$~~~~&~~~~",
        "~~~(++)~~~~~~~~~~~~~~~(+)~~~~~",
        "~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~~a~~~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~~~~~~&~~~~~~~&~~~~~~~~",
        "~~~~~~~~~~~~(++)~~~~(++)~~~~~~",
        "~&~~~~~~~~~~~~~~~~~~~~~~~b~~~~",
        "(+)~~~~~~$$~~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~~$$~~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~&~~~~~~~~~~~~~~~&~~~~~",
        "~~~~~~~(+)~~~~~~~~~~~~~(++)~~~",
        "~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~~~~~d~~~~~~~~~~~~~$$~~",
        "~~~~~~~~~~~~~~~~~~&~~~~~~~$$~~",
        "~~~~&~~~~~~~~~~~~(+)~~~~~~&~~~",
        "~~~(+)~~~~~~~~~~~~~~~~~~~(+)~~",
        "~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",
        "~~~~~~~~~~~~~...~~~~~~~~~~~~~~",
        "~~~~~~~~~~~~..C.n~~~~~~~~~~~~~",
        "~~~~~~~~~~~..U.....~~~~~~~~~~~",
        "~~~~~~~~~~..o...h....~~~~~~~~~",
        "~~~~~~~~~~...L..+L...~~~~~~~~~",
        "~~~~~~~~~~..........~~~~~~~~~~",
        "~~~~~~~~~~~~~...~~~~~~~~~~~~~~",
        "~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",
    ]
    sound[28] = sound[28].replace("+", ".")
    R.add(Map("bellwater_sound", sound, heights=["3" * 30] * 6
        + ["0" * 12 + "3" * 9 + "0" * 9] * 2 + ["0" * 30] * 6
        + ["0" * 9 + "22" + "0" * 19] * 2 + ["0" * 30] * 3
        + ["0" * 26 + "22" + "00"] * 2 + ["0" * 30] * 11,
        ground="sand", path="stone", water="sea", rock="basalt",
        crag="crag",
        props=props(music="bellwater_sound", heal="bellwater", weather="rain",
                    battle_bg="water", encounter_chance=10,
                    fly_name="Bellwater Sound"),
        markers={
        "c": door("chapel", "drowned_chapel"),
        "a": trainer("Choir Elder Faye", "npc-choir2",
                     "gothorita:48|lampent:48|mismagius:48", "beat_faye",
                     "Faye: Turn your boat around. Some of us came here to"
                     " sleep.", "Faye: ...My husband's down there. In the"
                     " dream, he isn't.", facing="down", sight=4,
                     music="battle_choir"),
        "b": trainer("Choir Elder Ansgar", "npc-choir",
                     "banette:48|cofagrigus:48|sableye:48", "beat_ansgar",
                     "Ansgar: The Deacon said you'd come. He said you'd be"
                     " kind. Kindness is cruel here.",
                     "Ansgar: Go on, then. Ring your alarm clock.",
                     facing="left", sight=4, music="battle_choir"),
        "d": trainer("Bureau Diver Krill", "npc-swimmer2",
                     "lanturn:49|jellicent:48", "beat_krill",
                     "Krill: Survey team! We've got two days to map the"
                     " Sound before they open the sea-gates. Out of the"
                     " way!", "Krill: Two days. Then none of this"
                     " matters.", facing="right", sight=4,
                     music="battle_bureau"),
        "h": npc("Medic Lorne", "npc-officer2", "heal_bellwater"),
        "o": npc("Officer Sedge", "npc-officer", "tent_officer",
                 facing="right"),
        "n": sign("BUREAU FIELD TENT - Bellwater Survey|Flood-gate"
                  " countdown chalked on a board: 2"),
    }))
    m = R.maps["bellwater_sound"]
    cx, cy = m.at("c")
    m.markers["_steeples"] = {(cx, cy - 2): "top"}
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
        props=props(music="drowned_chapel", heal="bellwater", battle_bg="indoor",
                    cave_encounters=True, encounter_chance=14,
                    escape_point={"map": "bellwater_sound", "tile": [16, 4]}),
        markers={
        "m": {"tile": "mat", "to": ("bellwater_sound", "c")},
        "a": trainer("Choir Elder Brannoch", "npc-choir",
                     "dusknoir:50|chandelure:49", "beat_brannoch",
                     "Brannoch: You surfed across a drowned church to wake"
                     " people up. Do you hear yourself?",
                     "Brannoch: ...The Deacon's upstairs.", facing="right",
                     sight=4, music="battle_choir"),
        "b": trainer("Choir Elder Isolde", "npc-choir2",
                     "gothitelle:50|froslass:49", "beat_isolde",
                     "Isolde: Sixty years ago, the water came in through"
                     " those doors. We were children. We remember.",
                     "Isolde: Pillow's a good girl. She only did what"
                     " Ilse asked.", facing="left", sight=4,
                     music="battle_choir"),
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
        props=props(music="belfry", heal="bellwater", battle_bg="indoor"),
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
    R.connect("ferrows_landing", "north", "peatwater_causeway", 15, 12)
    R.connect("peatwater_causeway", "north", "mossgrave", 12, 14)
    R.connect("mossgrave", "north", "glowcap_wood", 14, 15)
    R.connect("glowcap_wood", "north", "saltreach", 15, 16)
    R.connect("saltreach", "north", "brinewhite_flats", 16, 13)
    R.connect("brinewhite_flats", "north", "lamplight_point", 13, 12)
    R.connect("lamplight_point", "east", "tidewrack_shore", 10, 0)
    R.connect("tidewrack_shore", "north", "bellwater_sound", 13, 13)
    # positions that depend on the layouts
    sr, bw = R.maps["saltreach"], R.maps["bellwater_sound"]
    x, y = sr.at("x")
    for name in ("salt_mine", "salt_mine_deep"):
        R.maps[name].props["escape_point"] = {"map": "saltreach",
                                              "tile": [x, y + 2]}
    x, y = bw.at("c")
    R.maps["drowned_chapel"].props["escape_point"] = {
        "map": "bellwater_sound", "tile": [x, y + 1]}
    x, y = bw.at("h")
    HEAL["bellwater"] = {"map": "bellwater_sound", "tile": [x, y + 1]}
    for m in R.maps.values():
        if m.props.get("heal_point", {}).get("map") == "bellwater_sound":
            m.props["heal_point"] = HEAL["bellwater"]
    story.POS.update({(name, mk): list(m.at(mk)) for name, m in R.maps.items()
                      for mk in m.pos})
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
    import velmire_music
    import velmire_title
    velmire_title.main()                 # title/*.png
    velmire_music.main(["--quiet"])      # audio/songs.json


if __name__ == "__main__":
    main()
