# {{GAME_NAME}}

A game folder for the pokemon-python engine, made with `pkmn-new-game`.

```
python src/build.py        # regenerate everything from src/
pkmn-lint .                # check the folder
pkmn-play --game .         # play it
python src/score.py --check
```

- `src/layouts.py`: the maps' shapes (Canvas for outdoors, ASCII rooms)
- `src/build.py`: what stands where (markers), map properties, sprites
- `src/story.py`: scripts, encounters and the manifest
- `src/score.py`: the music; `src/palette.py`: the colours
- `STORY.md`, `ART.md`: the bible and the art sheet; fill them in first
- `gates.json`, `route.json`: inputs for the check and playtest tools

The kit's guide is `docs/KIT.md` in the engine repository.
