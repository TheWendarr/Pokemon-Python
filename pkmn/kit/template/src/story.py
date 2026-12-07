"""{{GAME_NAME}}'s words: every event script, wild encounters and the
manifest (game.json). The script helpers are pkmn/kit/story.py; the
steps they build are in AUTHORING.md ("Scripts").

Story state:
  met_elder        the elder has given you supplies
"""
from __future__ import annotations

from pkmn.kit.story import flag, give_item, if_flag, say

GAME_ID = "{{GAME_ID}}"
NAME = "{{GAME_NAME}}"


def scripts() -> dict:
    S: dict = {}
    S["mom"] = [
        say("MOM: Let me look after your partner."),
        {"heal": True},
        say("MOM: There, good as new. The elder wanted a word, by the way."),
    ]
    S["elder"] = [if_flag("met_elder",
        [say("ELDER: The tall grass is south of the path. Mind your partner.")],
        [say("ELDER: So you're setting out today.",
             "ELDER: Take these. Everyone needs a little help at first."),
         give_item("potion", 3),
         give_item("poke-ball", 5),
         flag("met_elder"),
         say("ELDER: Come back and tell me what you find.")])]
    return S


def slot(species, lo, hi, weight):
    return {"species": species, "min": lo, "max": hi, "weight": weight}


ENCOUNTERS = {
    "town": {
        "land": [slot("pidgey", 2, 4, 40), slot("sentret", 2, 4, 35),
                  slot("hoothoot", 3, 4, 25)],
    },
}


def manifest(dex: list) -> dict:
    return {
        "engine_version": "1.0",
        "game_id": GAME_ID,
        "name": NAME,
        "start": {"map": "home", "facing": "up"},
        "starter": {"species": "eevee", "level": 5},
        "bag": {"potion": 1},
        "money": 500,
        "title": {"text": NAME, "music": "town"},
        "dex": dex,
    }
