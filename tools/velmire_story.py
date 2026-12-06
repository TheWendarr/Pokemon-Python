"""Velmire's story: the three travellers, every event script, the boss
parties, wild encounters and the manifest. Map layouts and object
placement live in make_velmire_region.py; this file is the words.

Story state, for anyone extending it:
  hero_wren / hero_tamsin / hero_ansel   who you chose (var `hero` 1-3)
  arrived, checked_in, left_landing      Ferrow's Landing
  beat_hesper, can_cut                   Mossgrave
  beat_twins, beat_hale, met_kade,
  can_rock_smash                         Saltreach
  beat_lute, flats_open                  the mine and Lamplight
  met_bram (can_surf, can_flash)         Lamplight Point
  can_waterfall                          Tidewrack Shore (from Hale)
  beat_aldous, beat_bell, dawn           the Drowned Chapel; the end
"""
from __future__ import annotations

import json

# ── tiny script DSL ──────────────────────────────────────────────────


def say(*pages):
    return {"say": "|".join(pages)}


def flag(f):
    return {"set_flag": f}


def if_flag(f, then, else_=None):
    return {"if_flag": f, "then": list(then), "else": list(else_ or [])}


def when(cond, *steps):
    return {"when": cond, "do": list(steps)}


def pages(*ps):
    return {"pages": list(ps)}


def F(f):
    return {"flag": f}


def NOT(c):
    return {"not": c}


def ALL(*c):
    return {"all": list(c)}


# (map, marker) -> [x, y], filled in by make_velmire_region.build_region
# so scripts can name places on the maps instead of hard-coding tiles.
POS: dict = {}


def warp_to(map_id, marker, facing):
    x, y = POS[(map_id, marker)]
    return {"warp": {"map": map_id, "x": x, "y": y, "facing": facing}}


def by_hero(wren, tamsin, ansel):
    """Run a different step list for each traveller."""
    return if_flag("hero_wren", wren,
                   [if_flag("hero_tamsin", tamsin, ansel)])


def battle(name, party, flag_=None, prize=0, fmt="single", music=None,
           victory="victory_boss"):
    """A scripted battle. Story battles are boss fights: they take a boss
    `music` (see tools/velmire_score.py) and the boss victory fanfare."""
    b = {"trainer": name, "party": party, "prize": prize}
    if flag_:
        b["flag"] = flag_
    if fmt != "single":
        b["format"] = fmt
    if music:
        b["music"] = music
    if victory:
        b["victory"] = victory
    return {"battle": b}


def mon(species, level, moves, item=None, ability=None, nature=None,
        nickname=None, **kw):
    m = {"species": species, "level": level, "moves": list(moves)}
    if item:
        m["item"] = item
    if ability:
        m["ability"] = ability
    if nature:
        m["nature"] = nature
    if nickname:
        m["nickname"] = nickname
    m.update(kw)
    return m


def give(m):
    return {"give_pokemon": dict(m)}


# ── the three travellers ─────────────────────────────────────────────

HEROES = {
    "wren": {
        "name": "Wren", "full": "Wren Calloway", "sprite": "hero-wren",
        "var": 1,
        "team": lambda lv: [
            mon("audino", lv + 1, ["hyper-voice", "wish", "protect", "flamethrower"],
                item="leftovers", ability="regenerator", nature="bold",
                nickname="Tuppence"),
            mon("electabuzz", lv, ["thunder-punch", "ice-punch", "cross-chop",
                                   "light-screen"], ability="vital-spirit",
                nature="hasty"),
            mon("vigoroth", lv, ["slash", "bulk-up", "retaliate", "rock-slide"],
                ability="vital-spirit", nature="adamant"),
            mon("noctowl", lv, ["air-slash", "extrasensory", "roost", "hypnosis"],
                ability="insomnia", nature="modest", item="sharp-beak"),
        ],
    },
    "tamsin": {
        "name": "Tamsin", "full": "Tamsin Marsh", "sprite": "hero-tamsin",
        "var": 2,
        "team": lambda lv: [
            mon("quagsire", lv + 1, ["earthquake", "waterfall", "yawn", "recover"],
                item="leftovers", ability="unaware", nature="relaxed",
                nickname="Mudge"),
            mon("breloom", lv, ["spore", "rock-slide", "seed-bomb", "drain-punch"],
                ability="effect-spore", nature="jolly"),
            mon("lanturn", lv, ["discharge", "scald", "confuse-ray", "thunder-wave"],
                ability="volt-absorb", nature="calm"),
            mon("swanna", lv, ["air-slash", "surf", "roost", "tailwind"],
                ability="keen-eye", nature="timid", item="mystic-water"),
        ],
    },
    "ansel": {
        "name": "Ansel", "full": "Ansel Varga", "sprite": "hero-ansel",
        "var": 3,
        "team": lambda lv: [
            mon("musharna", lv + 1, ["psychic", "calm-mind", "yawn", "shadow-ball"],
                item="twisted-spoon", ability="synchronize", nature="modest",
                nickname="Nod"),
            mon("mismagius", lv, ["shadow-ball", "thunderbolt", "confuse-ray",
                                  "pain-split"], ability="levitate",
                nature="timid"),
            mon("golduck", lv, ["scald", "ice-beam", "psybeam", "calm-mind"],
                ability="cloud-nine", nature="modest"),
            mon("xatu", lv, ["air-slash", "future-sight", "confuse-ray", "roost"],
                ability="synchronize", nature="calm", item="sharp-beak"),
        ],
    },
}
ORDER = ("wren", "tamsin", "ansel")
# who spars with you at Saltreach (B) and at Lamplight (C)
SPAR_B = {"wren": "tamsin", "tamsin": "ansel", "ansel": "wren"}
SPAR_C = {"wren": "ansel", "tamsin": "wren", "ansel": "tamsin"}


def pick_hero(key):
    h = HEROES[key]
    others = [k for k in ORDER if k != key]
    steps = [
        {"move_npc": {"name": h["name"], "to": [8, 5]}},
        {"hide_npc": h["name"]},
        {"set_player": {"name": h["name"], "sprite": h["sprite"]}},
        flag(f"hero_{key}"),
        {"set_var": {"var": "hero", "value": h["var"]}},
        flag("chose_hero"),
    ]
    steps += [give(m) for m in h["team"](41)]
    steps += [{"face_npc": {"name": HEROES[o]["name"], "facing": "up"}}
              for o in others]
    return steps


# ── boss and rival parties ───────────────────────────────────────────

# Mags Thorne's gift after Hesper: one sleepless Pokemon per traveller,
# each covering the hard matchup their team would otherwise meet
# (Wren and Tamsin vs Aldous's ghosts, Ansel vs Hale's Honchkrow).
MAGS_GIFT = {
    "wren": mon("absol", 43, ["night-slash", "psycho-cut", "superpower",
                              "sucker-punch"], ability="super-luck",
                nature="adamant", nickname="Omen"),
    "tamsin": mon("banette", 43, ["shadow-claw", "sucker-punch",
                                  "will-o-wisp", "knock-off"],
                  ability="insomnia", nature="adamant", nickname="Stitch"),
    "ansel": mon("primeape", 43, ["close-combat", "u-turn", "rock-slide",
                                  "punishment"], ability="vital-spirit",
                 nature="jolly", nickname="Grudge"),
}

HESPER = [
    mon("wigglytuff", 44, ["sing", "hyper-voice", "ice-beam", "protect"],
        ability="cute-charm", nature="modest"),
    mon("lampent", 44, ["hex", "will-o-wisp", "flamethrower", "confuse-ray"],
        ability="flash-fire", nature="timid"),
    mon("mismagius", 45, ["shadow-ball", "thunderbolt", "perish-song", "protect"],
        item="spell-tag", ability="levitate", nature="timid"),
]
TWINS = [
    mon("primeape", 45, ["close-combat", "u-turn", "rock-slide", "punishment"],
        ability="vital-spirit", nature="jolly"),
    mon("magmar", 45, ["flamethrower", "thunder-punch", "confuse-ray", "smokescreen"],
        ability="vital-spirit", nature="modest"),
    mon("hypno", 44, ["psychic", "hypnosis", "thunder-wave", "dream-eater"],
        ability="insomnia", nature="calm"),
    mon("delibird", 44, ["ice-shard", "aerial-ace", "brick-break", "present"],
        ability="vital-spirit", nature="jolly"),
]
HALE = [
    mon("honchkrow", 43, ["sucker-punch", "brave-bird", "night-slash", "roost"],
        ability="insomnia", nature="adamant"),
    mon("hypno", 43, ["psychic", "hypnosis", "focus-blast", "nasty-plot"],
        ability="insomnia", nature="modest"),
    mon("vigoroth", 43, ["slash", "bulk-up", "retaliate", "rock-slide"],
        ability="vital-spirit", nature="adamant"),
    mon("electivire", 44, ["thunder-punch", "ice-punch", "cross-chop", "earthquake"],
        item="expert-belt", ability="motor-drive", nature="naive"),
]
LUTE_PARTY = [
    mon("golurk", 48, ["dynamic-punch", "earthquake", "shadow-punch", "curse"],
        ability="no-guard", nature="adamant"),
    mon("cofagrigus", 48, ["shadow-ball", "will-o-wisp", "haze", "toxic"],
        ability="mummy", nature="bold"),
    mon("dusknoir", 49, ["shadow-sneak", "ice-punch", "pain-split", "will-o-wisp"],
        item="leftovers", ability="pressure", nature="impish"),
]
ALDOUS = [
    mon("jellicent", 48, ["scald", "shadow-ball", "recover", "will-o-wisp"],
        ability="cursed-body", nature="bold"),
    mon("gothitelle", 48, ["psychic", "thunderbolt", "calm-mind", "rest"],
        ability="frisk", nature="calm", item="chesto-berry"),
    mon("mismagius", 49, ["shadow-ball", "thunderbolt", "nasty-plot", "protect"],
        ability="levitate", nature="timid"),
    mon("chandelure", 50, ["shadow-ball", "flamethrower", "energy-ball", "will-o-wisp"],
        item="spell-tag", ability="flash-fire", nature="modest"),
]
DREAMING_BELL = [
    mon("musharna", 52, ["psychic", "hypnosis", "dream-eater", "calm-mind"],
        ability="synchronize", nature="calm", nickname="Pillow"),
    mon("bronzong", 54, ["gyro-ball", "extrasensory", "hypnosis", "heal-bell"],
        item="leftovers", ability="levitate", nature="relaxed",
        nickname="Bellkeeper"),
]
HALE_REMATCH = [
    mon("honchkrow", 60, ["sucker-punch", "brave-bird", "night-slash", "roost"],
        ability="insomnia", nature="adamant", item="life-orb"),
    mon("hypno", 59, ["psychic", "focus-blast", "nasty-plot", "thunder-wave"],
        ability="insomnia", nature="modest"),
    mon("slaking", 60, ["return", "earthquake", "shadow-claw", "retaliate"],
        ability="truant", nature="adamant"),
    mon("magmortar", 60, ["flamethrower", "thunderbolt", "focus-blast", "will-o-wisp"],
        ability="vital-spirit", nature="modest"),
    mon("electivire", 61, ["thunder-punch", "ice-punch", "cross-chop", "earthquake"],
        item="expert-belt", ability="motor-drive", nature="naive"),
]
ALDOUS_REMATCH = [
    mon("jellicent", 61, ["scald", "shadow-ball", "recover", "will-o-wisp"],
        ability="cursed-body", nature="bold", item="leftovers"),
    mon("gothitelle", 61, ["psychic", "thunderbolt", "calm-mind", "rest"],
        ability="frisk", nature="calm", item="chesto-berry"),
    mon("dusknoir", 61, ["shadow-sneak", "ice-punch", "earthquake", "will-o-wisp"],
        ability="pressure", nature="impish"),
    mon("mismagius", 62, ["shadow-ball", "thunderbolt", "nasty-plot", "protect"],
        ability="levitate", nature="timid"),
    mon("chandelure", 63, ["shadow-ball", "flamethrower", "energy-ball", "calm-mind"],
        item="spell-tag", ability="flash-fire", nature="modest"),
]


def spar_party(key, lv):
    out = []
    for m in HEROES[key]["team"](lv):
        m = dict(m)
        m.pop("nickname", None)
        out.append(m)
    return out


# ── the scripts ──────────────────────────────────────────────────────

def heal(name, nurse, line):
    return [say(f"{nurse}: {line}"), {"heal": True},
            say(f"{nurse}: There. They're rested. Sleep is a strange gift"
                " to give, here, but it's the only one I have.")]


def item_once(fl, item, qty, found):
    return [if_flag(fl, [say("Nothing else here.")],
                    [say(found), {"give_item": {"item": item, "qty": qty}},
                     flag(fl)])]


def scripts() -> dict:
    S: dict = {}

    # ── Prologue: the night ferry ───────────────────────────────────
    S["prologue"] = [
        {"screen": {"kind": "fade", "color": [0, 0, 0], "frames": 50}},
        say("The night ferry MARGUERITE, an hour out of Halvard.",
            "Rain on the deck. No lights on the far shore at all."),
        say("Capt. Brask: That's the lot of you, then. Last three"
            " volunteers through the Hush Line before the Bureau shuts it"
            " for good.",
            "Capt. Brask: I'll need a name for the manifest. Just one of"
            " you'll do; I'm a slow writer."),
        {"choice": {"prompt": "Who are you?", "options": [
            {"label": "Wren Calloway", "then": [
                say("Wren: Wren Calloway. Cordon Bureau field medic,"
                    " second year. I've been posted to the clinics."),
                say("Capt. Brask: A Bureau coat. Well, they'll be glad of"
                    " a medic. Nobody else is awake to be glad of"
                    " anything.")] + pick_hero("wren")},
            {"label": "Tamsin Marsh", "then": [
                say("Tamsin: Tamsin Marsh. I'm from the Landing. My"
                    " brother's there."),
                say("Capt. Brask: Marsh... Pip Marsh's sister? Your pass"
                    " says 'bog survey assistant'. Funny. It's in the"
                    " Bureau's own handwriting, but the ink's still wet.",
                    "Capt. Brask: Don't worry. I can't read in the dark.")]
                + pick_hero("tamsin")},
            {"label": "Ansel Varga", "then": [
                say("Ansel: Ansel Varga. Formerly of the Halvard"
                    " Institute. Department of dream studies."),
                say("Capt. Brask: Formerly. They don't send formerlies.",
                    "Ansel: No. They don't.")] + pick_hero("ansel")},
        ]}},
        by_hero(
            [say("Tamsin: I'm Tamsin. Bog guide, sort of. Don't look at"
                 " my pass too hard, Bureau.",
                 "Ansel: Ansel Varga. I study sleep. Or I did. I'd like"
                 " to know what's happening over there before your"
                 " people decide what to do about it.")],
            [say("Wren: Wren Calloway, Bureau medical corps. Hi. Your"
                 " pass is a forgery, by the way.",
                 "Wren: ...I won't say anything. I have a brother too.",
                 "Ansel: Ansel Varga. The Institute threw me out for"
                 " writing about Musharna. Now look where we are.")],
            [say("Wren: Wren Calloway, Bureau medical corps. You're the"
                 " one who wrote that paper. The one they banned.",
                 "Ansel: Mm.",
                 "Tamsin: Tamsin Marsh. I live there. Lived. Am"
                 " living. Whichever it is when your whole town's"
                 " asleep.")]),
        say("Capt. Brask: Twenty-three days ago the delta went quiet.",
            "Capt. Brask: Night shift at the salt mine first. Then the"
            " ferrymen. Then everyone. They lie down where they stand"
            " and they don't wake, and if you lean in close they're all"
            " saying the same thing.",
            "Capt. Brask: 'Can you hear the bell?'"),
        {"screen": {"kind": "flash", "color": [255, 220, 150], "frames": 30}},
        say("Lights out on the water. Lanterns, a dozen of them, drifting"
            " in a line toward the north.",
            "Capt. Brask: Choir boats. The Lantern Choir. They go out"
            " every night now, singing. The Bureau says they're mad.",
            "Capt. Brask: The Bureau says the delta floods at the new"
            " moon if it hasn't woken up. That's nine days. Don't ask me"
            " which lot is madder."),
        say("Capt. Brask: Ferrow's Landing. Hold on to something; there's"
            " nobody awake on the quay to catch a rope."),
        {"screen": {"kind": "fade", "color": [0, 0, 0], "frames": 40}},
        warp_to("ferrows_landing", "i", "up"),
    ]
    S["brask_deck"] = [say("Capt. Brask: Rain's not letting up. It never"
                           " does, coming into the delta.")]
    S["deck_wren"] = [say("Wren: Bureau training says the Quiet is"
                          " probably an airborne pathogen. Bureau"
                          " training also says to keep my coat buttoned.")]
    S["deck_tamsin"] = [say("Tamsin: Pip's nine. He's been asleep for"
                            " twenty-three days. I've counted every one.")]
    S["deck_ansel"] = [say("Ansel: Listen. ...No. Nothing yet.")]

    # ── 1. Ferrow's Landing ─────────────────────────────────────────
    S["arrive_landing"] = [
        say("Ferrow's Landing. The quay is empty except for the rain."),
        by_hero(
            [say("Tamsin: I'm going to see Pip. You should check in at the"
                 " Bureau Post, Wren. Your captain's waiting, I bet.",
                 "Ansel: I'll find somewhere to sit and listen. Good"
                 " luck, both of you.")],
            [say("Wren: I have to report to the Bureau Post. Come with me"
                 " if you want a real pass, Tamsin. Captain Hale's not a"
                 " monster.",
                 "Ansel: And I am going to sit somewhere dry and listen."
                 " Go and see your brother.")],
            [say("Wren: I have to report to the Post. You two should"
                 " check in too, or they'll stop you at the gate.",
                 "Tamsin: Pip first. Then the Bureau. Then the rest of the"
                 " world.")]),
        say("The other two head up the quay into the rain."),
        flag("arrived"),
    ]
    S["gate_check"] = [
        say("Officer Brin: Hold it. Nobody goes north on the Causeway"
            " without checking in at the Bureau Post first.",
            "Officer Brin: That's the building with the slate roof. I"
            " know. They all look grey in this rain."),
        warp_to("ferrows_landing", "z", "down"),
    ]
    S["officer_brin"] = pages(
        when(None, say("Officer Brin: My Pokemon has Insomnia. I've got"
                       " coffee. Between us we've had about four hours'"
                       " sleep this week.",
                       "Officer Brin: The Post's on the left. Captain Hale"
                       " is in.")),
        when(F("checked_in"), say("Officer Brin: You're cleared. Stay on"
                                  " the boards in the bog, and if you hear"
                                  " singing, walk the other way.")),
        when(F("dawn"), say("Officer Brin: I slept eleven hours last"
                            " night. In my bed. Like a person.")),
    )
    S["hale_post"] = pages(
        when(None,
             say("Capt. Hale: You came in on the Marguerite. Good. I'm"
                 " Captain Roan Hale, Cordon Bureau, and I'm running"
                 " short on people who are awake."),
             by_hero(
                 [say("Capt. Hale: Calloway. Your posting says clinics."
                      " I'm changing it. Mossgrave went silent three days"
                      " ago; I need eyes there. Medical eyes.")],
                 [say("Capt. Hale: Marsh. I know a forged pass when I see"
                      " one. I signed the original.",
                      "Capt. Hale: ...Your brother's in the house by the"
                      " quay. I check on him myself every morning.",
                      "Capt. Hale: You know the bog better than any of my"
                      " people. Help me and the pass becomes real.")],
                 [say("Capt. Hale: Dr Varga. The Institute sent us your"
                      " file. They seemed keen we not let you near any"
                      " Musharna.",
                      "Capt. Hale: The Director thinks the Munna and"
                      " Musharna are spreading it. Maybe you'd like to"
                      " prove her wrong. Mossgrave first.")]),
             say("Capt. Hale: Mossgrave is north, over Peatwater"
                 " Causeway. We lost contact three days ago. There's a"
                 " Choir chapel there.",
                 "Capt. Hale: Find out what's going on, then report to"
                 " Saltreach. That's where I'll be. The Director wants"
                 " everyone in Saltreach.",
                 "Capt. Hale: And {player}? The Bureau's deadline is the"
                 " new moon. Nine days. I'd like to be wrong about what"
                 " happens after that."),
             flag("checked_in"), flag("left_landing")),
        when(F("checked_in"), say("Capt. Hale: Mossgrave. North. Go.")),
    )
    S["bureau_clerk"] = pages(
        when(None, say("Clerk Sallow: Forms in triplicate, please. ...Sorry."
                       " Habit. Nobody's sent a form in three weeks.")),
        when(F("checked_in"), say("Clerk Sallow: The map on the wall's got"
                                  " every village the Bureau's lost"
                                  " contact with. That's... all of them,"
                                  " now, except Saltreach.")),
    )
    S["landing_dockhand"] = pages(
        when(None, say("Dockhand: I was on the night ferry when it started."
                       " Came back, and the whole quay was asleep. My mum."
                       " My dog.",
                       "Dockhand: I sleep at the end of the pier now. If I"
                       " drop off, at least I'll fall in and wake up.")),
        when(F("dawn"), say("Dockhand: Mum's making soup for the whole"
                            " street. Even the Bureau. Even the dog.")),
    )
    S["landing_lamplighter"] = pages(
        when(None, say("Lamplighter: I keep lighting the lamps. Nobody's"
                       " awake to see 'em. Habit, or hope. I can't tell"
                       " which these days.")),
        when(F("dawn"), say("Lamplighter: Didn't need to light 'em"
                            " tonight. Everybody had their windows lit.")),
    )
    S["landing_rationer"] = [say("Rationer: Bureau rations, one per"
                                 " person, waking or sleeping. The sleeping"
                                 " ones don't seem to need them. That's"
                                 " the part that scares me.")]
    S["shop_landing"] = [
        say("Clerk Hollis: Open as long as I'm awake. Which is always."),
        {"shop": {"items": ["super-potion", "hyper-potion", "full-heal",
                            "revive", "great-ball", "ultra-ball",
                            "super-repel", "escape-rope"]}},
    ]
    S["heal_landing"] = heal("landing", "Nurse Odile",
                             "Rest your team. I'll watch them.")
    S["clinic_pc"] = [say("You switch on the clinic's PC."), {"pc": True}]
    S["pip_asleep"] = pages(
        when(None, say("A boy asleep in a narrow bed. Somebody has tucked"
                       " the blanket in carefully.",
                       "Pip: ...Mum, the bell's ringing... can I go and"
                       " see the boats...")),
        when(F("hero_tamsin"),
             say("Pip is asleep. His hair's grown. He's holding the"
                 " carved Quagsire you whittled him last spring.",
                 "Tamsin: Hey, Pipsqueak. I'm going to fix this. I'm"
                 " going to find whoever's ringing that bell and I'm"
                 " going to make them stop.",
                 "Pip: ...Tam? ...it's nice here, Tam..."),
             flag("visited_pip")),
    )
    S["marsh_mother_dawn"] = [by_hero(
        [say("Mrs Marsh: You're the Bureau girl who came with my Tamsin."
             " She told me. Thank you. Sit; there's tea.")],
        [say("Mrs Marsh: Tam. Oh, Tam. You came back for us.",
             "Mrs Marsh: Pip won't stop talking about it. He says he was"
             " somewhere warm, and you came and called him home.")],
        [say("Mrs Marsh: You're the dream man, aren't you? Tamsin's"
             " friend. She says you knew what it was before anyone.",
             "Mrs Marsh: Pip dreamt of his father. He's been quiet all"
             " morning. Not sad. Just... quiet.")])]
    S["pip_dawn"] = [by_hero(
        [say("Pip: You're the medic! Tam says you're all right for a"
             " Bureau person. Did you see the bell? I heard it in my"
             " dream!")],
        [say("Pip: TAM! Tam, I was asleep for twenty-three WHOLE DAYS."
             " That's a record! Nobody at school has slept that long!",
             "Tamsin: ...Yeah, Pip. You win.")],
        [say("Pip: Are you the man who studies dreams? Mine had a big"
             " pink Pokemon in it. It was crying.")])]
    S["cottage_dawn"] = [say("Grandfather: I'd started a very angry"
                             " letter to Halvard. I think I'll finish"
                             " it, actually. They were going to flood us"
                             " again.")]
    S["scholar_ivo"] = pages(
        when(None, say("Scholar Ivo: I came to study the Quiet. The"
                       " Institute won't take my calls; they think I'm"
                       " asleep too.",
                       "Scholar Ivo: The sleepers' brain readings are"
                       " identical. All of them. As if they were dreaming"
                       " the same dream.")),
        when(F("hero_ansel"),
             say("Scholar Ivo: Varga? Ansel Varga? They said you'd gone"
                 " mad! ...They said you'd been right, too, but quietly.",
                 "Scholar Ivo: You said a Musharna could carry a whole"
                 " town's dreams if it were sad enough. I laughed. I'm"
                 " not laughing now.")),
        when(F("dawn"), say("Scholar Ivo: One dream, shared by thousands,"
                            " and carried on a single Pokemon. I have"
                            " the most extraordinary paper to write and"
                            " absolutely nobody will believe it.")),
    )
    S["eel"] = pages(
        when(None,
             say("Old Eel: Ho. A waking face. Rare as a dry boot round"
                 " here.",
                 "Old Eel: I don't sleep much. Never have. Fifty years"
                 " on the water'll do that.",
                 "Old Eel: Here. Take my old rod. Fish don't care who's"
                 " asleep. Water's water."),
             {"give_item": {"item": "old-rod", "qty": 1}},
             say("You got the OLD ROD! Face water and press A to fish."),
             flag("got_old_rod")),
        when(F("got_old_rod"),
             say("Old Eel: I was a boy when Bellwater drowned. You'll hear"
                 " the Choir talk about it like it was yesterday. For"
                 " some of them, it was.")),
        when(F("dawn"), say("Old Eel: The bell rang this morning. Just"
                            " once. Like it was saying goodbye.")),
    )

    # ── 2. Peatwater Causeway ───────────────────────────────────────
    S["causeway_lanterns"] = [
        say("Lanterns, far out on the black water, moving slowly north."
            " Somebody out there is singing.")]

    # ── 3. Mossgrave ────────────────────────────────────────────────
    S["heal_mossgrave"] = heal("mossgrave", "Nurse Fennick",
                               "You came up the Causeway? Sit down before"
                               " you fall down.")
    S["mossgrave_gate"] = pages(
        when(None, say("Choir Acolyte: The wood is closed. Sister Hesper is"
                       " singing in the chapel. She'll tell you why.",
                       "Choir Acolyte: ...Besides. The brambles have grown"
                       " over the road. Nobody's been out to cut them.")),
    )
    S["hesper"] = pages(
        when(None,
             say("Sister Hesper: Shh. They're sleeping. Can't you see how"
                 " peaceful they are?",
                 "Sister Hesper: I sing to them. I'm guiding them home."
                 " Home to the bell."),
             by_hero(
                 [say("Sister Hesper: Ah. A Bureau coat. You've come to"
                      " count them. Put them in a ledger.")],
                 [say("Sister Hesper: Marsh. I know your mother. She's"
                      " asleep in her chair by the stove, isn't she? Is"
                      " she unhappy? Did she look unhappy to you?")],
                 [say("Sister Hesper: You're the one who wrote about"
                      " Musharna. Then you understand better than anyone."
                      " Dreams are kinder than waking.")]),
             say("Sister Hesper: The Deacon says the bell rings for everyone"
                 " we've lost. In the dream, they come back.",
                 "Sister Hesper: I won't let you wake them up."),
             battle("Sister Hesper", HESPER, "beat_hesper", 4400,
                    music="battle_boss_minor"),
             say("Sister Hesper: ...You fight like someone who has never"
                 " lost anybody.",
                 "Sister Hesper: Here. Read it, since you're so clever."),
             say("She drops a folded hymn sheet. The verse is underlined"
                 " twice:",
                 "'Bellwater calls the drowned home; ring, and they come"
                 " walking up out of the sea.'"),
             {"hide_npc": "Sister Hesper"},
             flag("got_hymn")),
        when(F("beat_hesper"),
             say("The chapel is quiet except for the sleepers' breathing.")),
    )
    S["mags"] = pages(
        when(None,
             say("Mags Thorne: Don't you dare tell me to lie down. I've"
                 " brewed coffee from every root in this wood, and I'm not"
                 " sleeping till I know what's doing this.",
                 "Mags Thorne: The Choir's taken over my chapel. Go and"
                 " tell that Hesper girl to stop singing at my"
                 " neighbours.")),
        when(F("beat_hesper"),
             say("Mags Thorne: You beat Hesper? Good. Not her fault. Her"
                 " little sister's in the Sound. Sixty years ago, I mean."
                 " She's never got over it.",
                 "Mags Thorne: 'Bellwater calls the drowned home.' Hah."
                 " Old hymn. They sang it at the memorial.",
                 "Mags Thorne: If you're going north, you'll need this."
                 " My pruning hook. Clears brambles like they owe it"
                 " money."),
             say("You got Mags' PRUNING HOOK!",
                 "Face a bramble and press A to cut it down."),
             flag("can_cut"), flag("got_hook"),
             say("Mags Thorne: And take this one too. It's sat up with me"
                 " every night since the quiet started. Hasn't shut its"
                 " eyes once. I can't stand being watched."),
             by_hero(
                 [give(MAGS_GIFT["wren"]),
                  say("{player} received ABSOL!",
                      "Mags Thorne: Turned up on my step the night before"
                      " it all began. They say that's what they do.")],
                 [give(MAGS_GIFT["tamsin"]),
                  say("{player} received BANETTE!",
                      "Mags Thorne: Someone's old doll. Never sleeps."
                      " Good with ghosts, which is more than I can say"
                      " for the Choir.")],
                 [give(MAGS_GIFT["ansel"]),
                  say("{player} received PRIMEAPE!",
                      "Mags Thorne: Too angry to sleep. I know the feeling."
                      " It'll pick a fight with anything in a uniform.")]),
             flag("got_mags_gift")),
        when(F("got_hook"),
             say("Mags Thorne: The Glowcap Wood's north. Bureau's been"
                 " carting Munna through it in crates. Crates! As if"
                 " they're cabbages.")),
        when(F("dawn"),
             say("Mags Thorne: Twenty-three days and I didn't sleep once."
                 " Now I could sleep for a week. Out. Shoo.")),
    )
    S["headbutt_boy"] = pages(
        when(None,
             say("Bertie: Everyone's asleep, so I've been practising!"
                 " If you knock a tree just right, Pokemon fall out!",
                 "Bertie: Here, I'll show you how. Lean in, then BONK!"),
             say("Bertie taught you HEADBUTT!",
                 "Face a tree with a thick trunk and press A to shake"
                 " it."),
             flag("can_headbutt")),
        when(F("can_headbutt"),
             say("Bertie: The big trees in the Glowcap Wood are the best."
                 " Noctowl fall out of those. Grumpy ones.")),
    )
    S["mrs_aster"] = pages(
        when(None, say("Mrs Aster: My husband fell asleep in the garden. I"
                       " carried him in myself. I didn't know I still"
                       " could.",
                       "Mrs Aster: He's smiling. Isn't that awful? I'd"
                       " rather he looked frightened.")),
        when(F("dawn"), say("Mrs Aster: He woke up and asked what was for"
                            " dinner. Twenty-three days and he wants"
                            " dinner!")),
    )
    S["mossgrave_villager_dawn"] = [say("Villager: The caps stopped glowing"
                                        " so bright. I think they'd been"
                                        " keeping watch.")]

    # ── 4. Glowcap Wood ─────────────────────────────────────────────
    S["munna_crate"] = [
        say("A Bureau crate with air holes. Something pink is floating"
            " inside it, turned toward the coast.",
            "It isn't asleep. It's listening."),
        by_hero([say("Wren: That's not how you transport a patient.")],
                [say("Tamsin: They're taking them to Saltreach. To the"
                     " pens. Everybody knows what pens are for.")],
                [say("Ansel: Look at it. It's not sick. It's following"
                     " something.")]),
    ]

    # ── 5. Saltreach ────────────────────────────────────────────────
    S["heal_saltreach"] = heal("saltreach", "Nurse Halloran",
                               "Welcome to Saltreach. The only town on"
                               " the delta with its eyes open.")
    S["shop_saltreach"] = [
        say("Clerk Ottilie: Bureau prices. Don't argue, I didn't set them."),
        {"shop": {"items": ["hyper-potion", "max-potion", "full-heal",
                            "revive", "ultra-ball", "dusk-ball",
                            "max-repel", "escape-rope", "x-attack",
                            "x-sp-atk"]}},
    ]
    S["pen_munna"] = [
        say("A Munna, floating in the corner of the pen. It doesn't look at"
            " you. It's looking out to sea."),
        if_flag("beat_hale",
                [say("All of the Munna in the pen are facing the same"
                     " way. North-west. Toward the Sound.")]),
    ]
    S["twins"] = pages(
        when(None,
             say("Officer Ada: Pens are off-limits!",
                 "Officer Ebb: Captain's orders!",
                 "Officer Ada: We do everything together, so we'll fight"
                 " you together!"),
             battle("Officers Ada & Ebb", TWINS, "beat_twins", 5400,
                    fmt="double", music="battle_boss_medium"),
             say("Officer Ebb: Two on two and we still lost?",
                 "Officer Ada: The Captain's inside. Don't tell him we let"
                 " you in."),
             {"hide_npc": "Officer Ada"}, {"hide_npc": "Officer Ebb"}),
    )
    S["hale_pens"] = pages(
        when(None,
             say("Capt. Hale: {player}. You went to Mossgrave."),
             by_hero(
                 [say("Wren: The Choir's singing them to sleep, sir. And"
                      " they've got a hymn about Bellwater.",
                      "Wren: The Munna aren't sick. I checked. Nobody"
                      " wanted me to check.")],
                 [say("Tamsin: Your Munna aren't the problem, Hale. The"
                      " Choir's got something to do with it, and it's"
                      " about Bellwater. Everything here is about"
                      " Bellwater.")],
                 [say("Ansel: The Munna aren't spreading it, Captain."
                      " They're answering it. You have a pen full of"
                      " compasses.")]),
             say("Capt. Hale: The Director has a cull order on her desk."
                 " Tomorrow morning, every Munna and Musharna in this pen.",
                 "Capt. Hale: I'm not going to let you open that gate"
                 " on the strength of a hymn. Convince me."),
             battle("Capt. Hale", HALE, "beat_hale", 7200,
                    music="battle_boss_medium"),
             say("Capt. Hale: ...All right. All right."),
             {"screen": {"kind": "flash", "color": [255, 255, 255],
                         "frames": 20}},
             say("Behind him, every Munna in the pen turns at once. They"
                 " all face the same direction: north-west, toward the"
                 " sea.",
                 "Capt. Hale: ...They do that every night at the same"
                 " time. I told myself it was nothing.",
                 "Capt. Hale: Go and see the Director. Tell her what you"
                 " told me. She won't listen, but tell her."),
             {"hide_npc": "Capt. Hale"}),
    )
    S["kade"] = pages(
        when(None,
             say("Director Kade: Imogen Kade. I run the Hush Line. You're"
                 " standing in my office covered in salt; I assume you"
                 " want something.")),
        when(F("beat_hale"),
             say("Director Kade: Hale sent you. He's gone soft. He's"
                 " allowed to; I'm not.",
                 "Director Kade: Let me tell you about arithmetic. The"
                 " delta has forty thousand people in it. Halvard has two"
                 " million. The Quiet is spreading a mile a week.",
                 "Director Kade: If it reaches Halvard, there's no"
                 " cordon. No clinics. Nobody awake to run the sea-gates."),
             by_hero(
                 [say("Wren: You'd drown them. Like Bellwater.",
                      "Director Kade: I'd evacuate the waking and flood"
                      " the fields. The sleepers... we can't move them"
                      " all, Calloway. You know we can't.")],
                 [say("Tamsin: My brother's in the Landing.",
                      "Director Kade: I know. I'm sorry. I mean that,"
                      " for what it's worth to you. It isn't much.")],
                 [say("Ansel: It isn't a disease. It's a dream. Somebody"
                      " is dreaming it, and something is ringing it.",
                      "Director Kade: Then find the somebody, Dr Varga.")]),
             say("Director Kade: You have until the new moon. Two days."
                 " Then the gates open.",
                 "Director Kade: The Choir comes and goes through the old"
                 " salt mine, under the cliffs to the west. The Flats are"
                 " barricaded. Ask Foreman Rusk about the mine. She"
                 " won't like you, but she'll like me less."),
             flag("met_kade")),
        when(F("met_kade"),
             say("Director Kade: Two days. Go.")),
        when(F("dawn"),
             say("Director Kade: I've told Halvard to close the sea-gate"
                 " order. They asked me to explain what happened.",
                 "Director Kade: I said a little girl woke up. They didn't"
                 " find that very scientific.",
                 "Director Kade: Thank you, {player}. I'd have done it,"
                 " you know. I want you to know I'd have done it.")),
    )
    S["hq_officer"] = [say("Officer: The Director doesn't sleep. I don't"
                           " mean the Quiet. I mean she just doesn't.")]
    S["hq_archivist"] = pages(
        when(None, say("Archivist: Sixty years of Bureau records and the"
                       " Bellwater file is the only one that's sealed.",
                       "Archivist: I've read it anyway. The salt company"
                       " broke the dike so the tide would take the village"
                       " instead of the pans. The Bureau signed off on it.")),
        when(F("dawn"), say("Archivist: The Director's ordered the"
                            " Bellwater file unsealed. Every word.")),
    )
    S["rusk"] = pages(
        when(None,
             say("Foreman Rusk: Ida Rusk. Mine's closed. Bureau's orders,"
                 " my orders, God's orders. Pick one.")),
        when(F("met_kade"),
             say("Foreman Rusk: Kade sent you. Course she did.",
                 "Foreman Rusk: The Choir's been using my old workings to"
                 " get lanterns to the coast. Comes out at Lamplight Point,"
                 " past the deep tunnel.",
                 "Foreman Rusk: Entrance has caved in. Here. My old pick."
                 " Don't lose it; it was my dad's."),
             say("You got Foreman Rusk's MINER'S PICK!",
                 "Face cracked rubble and press A to smash it."),
             flag("can_rock_smash"), flag("got_pick")),
        when(F("got_pick"),
             say("Foreman Rusk: West wall of town, past the old sign. Mind"
                 " the deep tunnel; it floods at high tide, and it's"
                 " darker than a Bureau budget.")),
        when(F("dawn"),
             say("Foreman Rusk: The night shift woke up at the bottom of"
                 " my mine wondering why their lamps were out. Twenty-three"
                 " days' back pay. Kade can sort that out.")),
    )
    S["old_wenna"] = [say("Old Wenna: I was eight when Bellwater flooded."
                          " I can still hear the chapel bell. It rang"
                          " until the water reached it.",
                          "Old Wenna: Then it stopped, and nobody ever"
                          " rang it again. Until now, I think.")]
    S["saltreach_worker"] = [say("Saltworker: The sun's so bright on the"
                                 " pans you can't sleep even if you"
                                 " wanted to. Maybe that's why Saltreach"
                                 " is still awake.")]
    S["saltreach_medic"] = [say("Bureau Medic: We've had forty people"
                                " carried in from the Wood this week."
                                " They're all asleep, all saying the same"
                                " thing, and all of them have a fever of"
                                " exactly nothing.")]
    S["flats_guard"] = pages(
        when(None, say("Officer: Brinewhite Flats are closed. Quarantine."
                       " Nobody in, nobody out.")),
        when(F("met_kade"),
             say("Officer: The Director says you're to use the mine."
                 " Don't look at me like that, I just stand here.")),
    )
    S["spar_saltreach"] = spar("saltreach")

    # ── 6. The mine ─────────────────────────────────────────────────
    S["mine_item_1"] = item_once("item_mine1", "max-revive", 1,
                                 "Tucked behind a crate: a MAX REVIVE!")
    S["mine_item_2"] = item_once("item_mine2", "rare-candy", 1,
                                 "In a miner's lunch tin: a RARE CANDY!")

    # ── 7. Lamplight Point ──────────────────────────────────────────
    S["heal_lamplight"] = heal("lamplight", "Nurse Coralie",
                               "Up from the mine? You smell like salt and"
                               " lamp oil. Let me see them.")
    S["shop_lamplight"] = [
        say("Clerk Juno: The keeper lets me sell from his front room."
            " Anything for a sailor."),
        {"shop": {"items": ["hyper-potion", "max-potion", "full-restore",
                            "revive", "ultra-ball", "dive-ball", "net-ball",
                            "max-repel"]}},
    ]
    S["lamplight_arrive"] = [
        say("Fresh air. Sea wind. A lighthouse on the point, and its lamp"
            " is still lit."),
        say("Somewhere behind you, at the bottom of the Flats, a"
            " Bureau whistle blows twice. The barricade's being taken"
            " down; word must have come from the Director."),
        flag("flats_open"),
    ]
    S["lamplight_girl"] = [say("Girl: Ilse's my best friend. She's not"
                               " asleep. She went to see her mama.",
                               "Girl: Her mama's in the sea.")]
    S["bram"] = pages(
        when(None,
             say("Bram Moreau: You came up through the mine. Nobody's"
                 " come up through the mine in years except the Choir.",
                 "Bram Moreau: I'm Bram. I keep the light. My"
                 " granddaughter Ilse... she's gone. Four days now."),
             by_hero(
                 [say("Wren: The Bureau doesn't have her on any list,"
                      " sir. I'll make sure they do.")],
                 [say("Tamsin: Ilse Moreau? Little blonde thing with the"
                      " yellow coat and the Musharna? I used to row her out"
                      " to the seal rocks.")],
                 [say("Ansel: She has a Musharna, doesn't she?",
                      "Bram Moreau: How did you know that?")]),
             say("Bram Moreau: Her mother captained a ferry. Storm took"
                 " her this spring. Ilse stopped crying after a week.",
                 "Bram Moreau: She said Pillow ate all her bad dreams."
                 " Pillow's her Musharna. Fat as a cloud by the end of it.",
                 "Bram Moreau: Then the Quiet came. And Ilse went out one"
                 " night with Pillow, and a lantern, and a note: 'Gone to"
                 " see Mama at the bell.'"),
             say("Bram Moreau: There's no bell. Not any more. Only the"
                 " drowned chapel in the Sound, and nobody's rung that since"
                 " I was a boy.",
                 "Bram Moreau: Go upstairs. Look at her drawings. Then"
                 " come and tell me I'm wrong."),
             flag("met_bram"),
             say("Bram Moreau: ...And take these. You'll need to cross"
                 " water and see in the dark."),
             {"give_item": {"item": "good-rod", "qty": 1}},
             say("You got the GOOD ROD!"),
             say("Bram gives you a storm lantern and the key to his punt.",
                 "You got the KEEPER'S LANTERN! Dark caves are lit, and"
                 " wild Pokemon find you half as often.",
                 "You can use Bram's PUNT! Walk onto water to cross it."),
             flag("can_flash"), flag("can_surf")),
        when(F("met_bram"),
             say("Bram Moreau: The punt's at the end of the jetty. East"
                 " across the cove is Tidewrack Shore; north of that, the"
                 " Sound.",
                 "Bram Moreau: Bring her home. Please.")),
        when(F("dawn"),
             say("Bram Moreau: She's upstairs asleep. Properly asleep, the"
                 " ordinary kind. I keep going up to check she's"
                 " breathing.",
                 "Bram Moreau: She told me she said goodbye to her mother."
                 " That you stood there with her while she did it."),
             say("Bram Moreau: ...Thank you, {player}.")),
    )
    S["bram_punt"] = [if_flag("can_surf",
                              [say("Bram's punt, ready. Step onto the water"
                                   " to push off.")],
                              [say("A flat little punt, tied up tight. It"
                                   " isn't yours.")])]
    S["ilse_drawings"] = [
        say("Drawings, dozens of them, pinned all over the wall.",
            "A bell under water. A woman in a captain's hat standing next"
            " to the bell. A big pink shape like a cloud, with a little"
            " girl riding on it.",
            "In every one, the bell is ringing, and in every one, everybody"
            " is smiling."),
        by_hero([say("Wren: She's ten.")],
                [say("Tamsin: ...Oh, Ilse.")],
                [say("Ansel: A Musharna carries the dream. Something else"
                     " has to ring it. Something old, that lives in a"
                     " bell...")]),
    ]
    S["spar_lamplight"] = spar("lamplight")

    # ── 8. Tidewrack Shore ──────────────────────────────────────────
    S["hale_tidewrack"] = pages(
        when(None,
             say("Capt. Hale: Don't look so surprised. I took a boat."
                 " The Director doesn't know I'm here.",
                 "Capt. Hale: I read the Bellwater file. All of it. I'm"
                 " not going to be the man who opens the sea-gates on a"
                 " town full of sleeping children."),
             say("Capt. Hale: The chapel's on a rock in the middle of the"
                 " Sound. The old dike broke there, and the water comes"
                 " down off it in a fall.",
                 "Capt. Hale: Bureau survey kit. A climbing hook. You can"
                 " haul a boat right up the falls with it."),
             say("You got the Bureau's CLIMBING HOOK!",
                 "You can now go up waterfalls while crossing water."),
             flag("can_waterfall"), flag("got_hook2")),
        when(F("got_hook2"),
             say("Capt. Hale: North. There's a Bureau tent on a sandbar in"
                 " the Sound; my medic will patch your team up.",
                 "Capt. Hale: And {player}... whatever's up there, bring it"
                 " down gently.")),
    )

    # ── 9. Bellwater Sound ──────────────────────────────────────────
    S["heal_bellwater"] = heal("bellwater", "Medic Lorne",
                               "Captain Hale radioed ahead. Hold still.")
    S["tent_officer"] = [say("Officer Sedge: We're the survey team. Mapping"
                             " the Sound for the flood.",
                             "Officer Sedge: Two days. If you're going up"
                             " there, go now.")]

    # ── 10. The Drowned Chapel ──────────────────────────────────────
    S["chapel_item"] = item_once("item_chapel", "full-restore", 2,
                                 "In a dry pew box: two FULL RESTOREs!")
    S["aldous"] = pages(
        when(None,
             say("Deacon Aldous: Come up, then. Gently. She's sleeping.",
                 "Deacon Aldous: I'm Aldous Grey. I was nine when the water"
                 " came through those doors. I was in the belfry. My"
                 " father carried me up.",
                 "Deacon Aldous: My wife drowned in this Sound thirty"
                 " years later. Same water. Different storm."),
             say("Deacon Aldous: Do you know what it's like, to sleep and"
                 " see them again? Not a memory. Them. Laughing. Asking"
                 " where you've been.",
                 "Deacon Aldous: The bell rings, and everyone we lost comes"
                 " walking up out of the sea. That isn't a sickness. It's"
                 " a mercy."),
             by_hero(
                 [say("Wren: People are starving in their beds. The Bureau"
                      " will flood the delta in two days. That's not mercy.",
                      "Deacon Aldous: Then let them. We'll all be"
                      " somewhere better.")],
                 [say("Tamsin: My brother's nine. He doesn't need to see"
                      " anyone he's lost. He hasn't lost anyone yet.",
                      "Tamsin: You're stealing his whole life to give"
                      " yourself one more afternoon with your wife.")],
                 [say("Ansel: The dream belongs to a ten-year-old girl."
                      " You know that. You're keeping her here.",
                      "Deacon Aldous: I'm keeping her safe.")]),
             say("Deacon Aldous: I won't let you wake her."),
             battle("Deacon Aldous", ALDOUS, "beat_aldous", 10800,
                    music="battle_boss_major"),
             say("Deacon Aldous: ...",
                 "Deacon Aldous: She's behind the bell. Talk to her. If"
                 " she wants to wake, I won't stop her. I never could have."),
             {"hide_npc": "Deacon Aldous"}),
    )
    S["pillow"] = [say("Pillow, Ilse's Musharna. It's enormous, soft and"
                       " pink, and the dream-mist pouring from it smells"
                       " like sea air.",
                       "It looks at you with very tired eyes.")]
    S["ilse"] = pages(
        when(None,
             say("A little girl in a yellow raincoat, asleep against the"
                 " great bell. Deacon Aldous is in the way.")),
        when(F("beat_aldous"),
             say("Ilse: ...Are you here to see Mama too?",
                 "Ilse: She's just over there. Can't you see her? She's"
                 " got her captain's hat on.",
                 "Ilse: Pillow made it so nobody has to be sad. Everybody"
                 " gets to see their someone. The bell sings it to"
                 " everybody."),
             by_hero(
                 [say("Wren: Ilse, I'm a medic. My job is to help people"
                      " get better.",
                      "Wren: Your grandpa can't sleep. He's been keeping"
                      " the lighthouse lit every night so you can find"
                      " your way home.")],
                 [say("Tamsin: Ilse. It's Tamsin. I used to row you out to"
                      " the seal rocks, remember?",
                      "Tamsin: My little brother's asleep. He's nine. He"
                      " needs to wake up so he can get old. So do you.")],
                 [say("Ansel: I wrote about this. A sad enough dream, and a"
                      " big enough Musharna. I thought it was a theory.",
                      "Ansel: Pillow is so tired, Ilse. It's carrying"
                      " forty thousand dreams. Look at it.")]),
             say("Ilse: ...But if I wake up, Mama goes away again.",
                 "Ilse: I don't want to. I don't WANT to!"),
             {"screen": {"kind": "flash", "color": [255, 230, 160],
                         "frames": 40}},
             say("The great bell shudders. Something old and bronze unfolds"
                 " from the inside of it, and Pillow rises up beside it,"
                 " shaking with dream-mist.",
                 "The Dreaming Bell won't let her go!"),
             battle("The Dreaming Bell", DREAMING_BELL, "beat_bell", 0,
                    fmt="double", music="battle_final"),
             {"screen": {"kind": "flash", "color": [255, 255, 255],
                         "frames": 60}},
             say("The bell goes still. Pillow sinks to the floor and lies"
                 " there, breathing slowly, like something that has put down"
                 " a very heavy bag.",
                 "Ilse: ...Pillow? Pillow, are you all right?"),
             say("Ilse: ...Mama's still there. Just a little bit. Like when"
                 " you wake up and the dream's still in the room.",
                 "Ilse: Will you stay with me? While I say goodbye?"),
             say("You stay.",
                 "Ilse says goodbye to her mother. It takes a long time."
                 " Nobody hurries her."),
             say("Ilse: ...Okay. Okay. I'm ready.",
                 "Ilse: Bellkeeper? You can ring it now. The real way."),
             {"music": ""},
             {"screen": {"kind": "fade", "color": [255, 255, 255],
                         "frames": 90}},
             say("The bell rings once.",
                 "Across the Sound, across the Flats and the salt pans and"
                 " the glowcaps and the bog, all the way down to the quay at"
                 " Ferrow's Landing, forty thousand people open their eyes."),
             flag("dawn"),
             warp_to("ferrows_landing", "y", "up")),
    )
    S["epilogue"] = pages(
        when(None),
        when(ALL(F("dawn"), NOT(F("epilogue_done"))),
             {"music": "dawn"},
             {"screen": {"kind": "fade", "color": [255, 236, 200],
                         "frames": 60}},
             say("Ferrow's Landing. Morning. The rain has stopped.",
                 "Doors are open up and down the street. Somebody is"
                 " frying fish. Somebody else is laughing."),
             by_hero(
                 [say("You file your report from the Bureau Post. It is"
                      " the strangest report the Cordon Bureau has ever"
                      " received.",
                      "Captain Hale signs it without changing a word."
                      " Director Kade calls off the sea-gates by"
                      " telegram. Halvard asks for an explanation."
                      " Nobody has a good one.",
                      "Wren Calloway is posted to the Ferrow's Landing"
                      " clinic, permanently, at her own request.")],
                 [say("Pip comes running down the quay in his socks.",
                      "Tamsin doesn't get a pass from the Bureau. She"
                      " gets a medal, which is worse. She leaves it on"
                      " the mantelpiece and takes Pip out on the bog to"
                      " look for Stunfisk.")],
                 [say("The Institute writes to Ansel Varga. They would"
                      " like him to come back. They would like his notes."
                      " They would like to know if Musharna are dangerous.",
                      "Ansel writes back. One sentence: 'Only if you"
                      " make them carry too much.'",
                      "He stays in Lamplight, helping Ilse look after a"
                      " very tired Pillow.")]),
             say("Nine days later, the new moon rises over the delta.",
                 "Nobody floods anything.",
                 "THE END",
                 "...but the delta is awake now, and there's plenty still"
                 " to do. Captain Hale is waiting at the Post for a"
                 " rematch, the Deacon is still in his chapel, and Ilse"
                 " wants to see you at the lighthouse."),
             flag("epilogue_done")),
    )
    S["hale_postgame"] = pages(
        when(None,
             say("Capt. Hale: I've got a week's leave and nothing to do with"
                 " it. Do me a favour, {player}. One more battle. No"
                 " stakes this time."),
             battle("Capt. Hale", HALE_REMATCH, "beat_hale2", 12000,
                    music="battle_boss_major"),
             say("Capt. Hale: Ha! Still got it. Well. You've still got it."
                 " I'm just pleased to be awake.")),
        when(F("beat_hale2"),
             say("Capt. Hale: Kade's retiring. She's recommended me for"
                 " Director. Can you imagine? Me, at a desk.")),
    )
    S["aldous_postgame"] = pages(
        when(None,
             say("Deacon Aldous: I'm keeping the chapel. Someone should"
                 " ring the bell for the dead properly. Once a year, on the"
                 " spring tide.",
                 "Deacon Aldous: I saw her again, you know. My wife. She"
                 " told me off for keeping everyone up.",
                 "Deacon Aldous: Shall we? For old times' sake."),
             battle("Deacon Aldous", ALDOUS_REMATCH, "beat_aldous2", 12600,
                    music="battle_boss_major"),
             say("Deacon Aldous: Thank you. That was the most awake I've"
                 " felt in sixty years.")),
        when(F("beat_aldous2"),
             say("Deacon Aldous: Mind how you go on the falls.")),
    )
    S["ilse_gift"] = pages(
        when(None,
             say("Ilse: Pillow's sleeping a lot. The normal kind. Grandpa"
                 " says she's earned it.",
                 "Ilse: But look! There was a little one hiding in her fur."
                 " A Munna. It keeps following me around."),
             say("Ilse: I think it wants to go with you. You can call it"
                 " anything you like. I call it Bell."),
             give(mon("munna", 50, ["psychic", "moonlight", "calm-mind",
                                    "yawn"], nickname="Bell",
                      nature="calm", ability="synchronize")),
             say("You received BELL the Munna from Ilse!"),
             flag("got_bell")),
        when(F("got_bell"),
             say("Ilse: I'm going to be a ferry captain. Like Mama. Grandpa"
                 " says I'm allowed to be scared of the sea as long as I"
                 " learn to swim first.")),
    )
    return S


def spar(where):
    """The traveller-rival battle: hero B at Saltreach, hero C at Lamplight."""
    table = SPAR_B if where == "saltreach" else SPAR_C
    lv = 45 if where == "saltreach" else 48
    fl = f"beat_spar_{where}"
    lines = {
        ("saltreach", "tamsin"): ("Tamsin: Wren! You're still in the coat."
                                  " Hale's got you running errands, huh?",
                                  "Tamsin: Let's see if Bureau training's"
                                  " any good against bog-raised Pokemon!",
                                  "Tamsin: Okay. Okay! You're good. Go and"
                                  " get them, medic."),
        ("saltreach", "ansel"): ("Ansel: Tamsin. I've been listening to the"
                                 " Munna in the pens. They're humming.",
                                 "Ansel: Indulge me. I think better after a"
                                 " battle.",
                                 "Ansel: Thank you. I know where they're"
                                 " pointing now. The Sound. Bellwater."),
        ("saltreach", "wren"): ("Wren: Dr Varga! The Captain says you"
                                "'re the reason he's doubting the cull.",
                                "Wren: I have to know you're right before I"
                                " stick my neck out. Show me!",
                                "Wren: ...Fine. Fine! I'll talk to Hale."
                                " Don't make me regret it."),
        ("lamplight", "ansel"): ("Ansel: Wren. I came round by boat. Bram's"
                                 " granddaughter has a Musharna.",
                                 "Ansel: Before we go any further, I want"
                                 " to see you're ready for what's in that"
                                 " chapel.",
                                 "Ansel: You are. Go. I'll stay with"
                                 " Bram."),
        ("lamplight", "wren"): ("Wren: Tamsin! Hale finally signed your"
                                " pass. It only took the end of the world.",
                                "Wren: One battle. For luck. Medical"
                                " opinion.",
                                "Wren: Fully fit. Go bring that girl"
                                " home."),
        ("lamplight", "tamsin"): ("Tamsin: Ansel! You were right. All this"
                                  " time, you were right.",
                                  "Tamsin: Doesn't mean I won't beat you!",
                                  "Tamsin: Ugh. Okay. Go on, dream man. Go"
                                  " and wake everyone up."),
    }
    branches = {}
    for me in ORDER:
        rival = table[me]
        hi, dare, done = lines[(where, rival)]
        branches[me] = [say(hi, dare),
                        battle(HEROES[rival]["name"], spar_party(rival, lv),
                               fl, lv * 80, music="battle_rival",
                               victory="victory_trainer"),
                        say(done)]
    return pages(
        when(None, by_hero(branches["wren"], branches["tamsin"],
                           branches["ansel"])),
        when(F(fl), say("They wave you on. There's somewhere you need to"
                        " be.")),
    )


# ── wild Pokemon ─────────────────────────────────────────────────────

def slot(species, lo, hi, w):
    return {"species": species, "min": lo, "max": hi, "weight": w}


ENCOUNTERS = {
    "ferrows_landing": {
        "old_rod": [slot("tentacool", 36, 39, 50), slot("remoraid", 36, 39, 30),
                    slot("finneon", 37, 40, 20)],
        "good_rod": [slot("octillery", 42, 45, 40), slot("lumineon", 42, 45, 40),
                     slot("seaking", 42, 45, 20)],
        "surf": [slot("tentacool", 40, 43, 60), slot("pelipper", 41, 44, 40)],
    },
    "peatwater_causeway": {
        "land": [slot("wooper", 38, 40, 25), slot("quagsire", 40, 42, 15),
                 slot("croagunk", 38, 41, 20), slot("yanma", 39, 41, 15),
                 slot("stunfisk", 39, 42, 15), slot("munna", 38, 40, 10)],
        "surf": [slot("quagsire", 40, 43, 40), slot("lombre", 39, 42, 40),
                 slot("barboach", 38, 41, 20)],
        "old_rod": [slot("barboach", 37, 40, 70), slot("goldeen", 37, 40, 30)],
        "good_rod": [slot("whiscash", 42, 45, 50), slot("stunfisk", 41, 44, 30),
                     slot("seaking", 42, 44, 20)],
    },
    "glowcap_wood": {
        "land": [slot("foongus", 41, 43, 25), slot("amoonguss", 43, 45, 10),
                 slot("parasect", 42, 44, 15), slot("breloom", 43, 44, 10),
                 slot("misdreavus", 42, 44, 15), slot("venomoth", 42, 44, 15),
                 slot("munna", 41, 43, 10)],
        "headbutt": [slot("noctowl", 42, 45, 40), slot("heracross", 43, 45, 25),
                     slot("ariados", 42, 44, 35)],
    },
    "mossgrave": {
        "headbutt": [slot("noctowl", 42, 44, 60), slot("ariados", 41, 43, 40)],
    },
    "brinewhite_flats": {
        "land": [slot("sandslash", 44, 46, 25), slot("hippopotas", 44, 46, 20),
                 slot("vibrava", 45, 47, 15), slot("krokorok", 45, 47, 20),
                 slot("gligar", 44, 46, 20)],
    },
    "salt_mine": {
        "cave": [slot("boldore", 44, 46, 25), slot("woobat", 43, 45, 25),
                 slot("drilbur", 44, 46, 20), slot("golbat", 44, 46, 20),
                 slot("onix", 44, 46, 10)],
        "rock_smash": [slot("roggenrola", 42, 44, 50), slot("dwebble", 43, 45, 50)],
    },
    "salt_mine_deep": {
        "cave": [slot("boldore", 45, 47, 25), slot("swoobat", 46, 47, 20),
                 slot("excadrill", 46, 47, 10), slot("golbat", 45, 47, 25),
                 slot("dusclops", 45, 47, 20)],
        "surf": [slot("barboach", 44, 46, 50), slot("whiscash", 46, 48, 50)],
        "rock_smash": [slot("boldore", 44, 46, 60), slot("crustle", 45, 47, 40)],
    },
    "lamplight_point": {
        "land": [slot("pelipper", 45, 47, 25), slot("tranquill", 45, 47, 25),
                 slot("skarmory", 46, 47, 15), slot("rufflet", 45, 47, 15),
                 slot("swablu", 45, 46, 20)],
        "surf": [slot("tentacruel", 46, 48, 50), slot("wingull", 45, 47, 50)],
        "good_rod": [slot("corsola", 45, 48, 40), slot("seaking", 45, 48, 30),
                     slot("qwilfish", 45, 48, 30)],
    },
    "tidewrack_shore": {
        "land": [slot("kingler", 46, 48, 25), slot("crawdaunt", 46, 48, 25),
                 slot("gastrodon", 46, 48, 25), slot("pelipper", 46, 48, 25)],
        "surf": [slot("tentacruel", 46, 49, 35), slot("mantine", 47, 49, 20),
                 slot("wailmer", 46, 48, 25), slot("frillish", 46, 48, 20)],
        "old_rod": [slot("tentacool", 42, 45, 60), slot("finneon", 42, 45, 40)],
        "good_rod": [slot("corsola", 46, 49, 30), slot("octillery", 46, 49, 40),
                     slot("lumineon", 46, 49, 30)],
    },
    "bellwater_sound": {
        "surf": [slot("frillish", 47, 49, 35), slot("jellicent", 48, 50, 15),
                 slot("lanturn", 47, 49, 25), slot("wailmer", 47, 49, 25)],
        "old_rod": [slot("chinchou", 44, 46, 70), slot("finneon", 44, 46, 30)],
        "good_rod": [slot("relicanth", 47, 50, 25), slot("lumineon", 47, 50, 40),
                     slot("lanturn", 47, 50, 35)],
    },
    "drowned_chapel": {
        "cave": [slot("misdreavus", 48, 50, 25), slot("dusclops", 48, 50, 20),
                 slot("banette", 48, 50, 25), slot("lampent", 47, 49, 20),
                 slot("frillish", 48, 50, 10)],
        "surf": [slot("frillish", 48, 50, 60), slot("jellicent", 49, 51, 40)],
    },
}


# ── manifest ─────────────────────────────────────────────────────────

from velmire_title import LAYERS as TITLE_LAYERS  # noqa: E402


def manifest(dex):
    return {
        "engine_version": "1.0",
        "name": "Velmire: The Long Quiet",
        "start": {"map": "marguerite", "facing": "up"},
        "whiteout": {"map": "landing_clinic", "tile": [5, 6], "facing": "up"},
        "starter": None,
        "bag": {"hyper-potion": 5, "revive": 2, "full-heal": 2,
                "ultra-ball": 5, "escape-rope": 1},
        "money": 6000,
        "features": {
            "encounters": True, "trainers": True, "experience": True,
            "evolution": True, "move_replacement": True, "running": True,
            "menu_party": True, "menu_bag": True, "saving": True,
            "pokedex": True, "controls": True,
        },
        "settings": {"encounter_chance": 10},
        "title": {"text": "Velmire", "music": "title", "hide_text": True,
                  "scene": {"size": [256, 192], "layers": TITLE_LAYERS}},
        "dex": dex,
    }


def _species_in(obj, out):
    if isinstance(obj, dict):
        if "species" in obj:
            out.add(obj["species"])
        for v in obj.values():
            _species_in(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _species_in(v, out)


def write(out, region):
    S = scripts()
    with open(f"{out}/scripts.json", "w") as f:
        json.dump(S, f, indent=1)
    with open(f"{out}/encounters.json", "w") as f:
        json.dump(ENCOUNTERS, f, indent=1)
    species: set = set()
    _species_in(S, species)
    _species_in(ENCOUNTERS, species)
    for k in HEROES:
        _species_in(HEROES[k]["team"](41), species)
    for m in region.maps.values():
        for _, _, _, p in region.objects_for(m):
            party = p.get("party")
            if isinstance(party, str) and party.startswith("["):
                _species_in(json.loads(party), species)
            elif isinstance(party, str):
                species |= {x.split(":")[0] for x in party.split("|")}
    with open(f"{out}/game.json", "w") as f:
        json.dump(manifest(sorted(species)), f, indent=2)
