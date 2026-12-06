# codixel (vendored)

`pixel.js` is the pixel-art helper library from
[mankidev/codixel](https://github.com/mankidev/codixel) (MIT, see
`LICENSE`), copied unmodified from commit `604a9dc`. It is used by
`tools/make_battle_fx.js` to render the battle effect sprite sheets in
`pkmn/game/fx/`; the game itself never runs JavaScript.

`tools/codixel.py` is a Python port of its core (palette ramps, value
noise / fbm, Bayer-dithered field shading, the `Buf` drawing primitives),
so Python art tools can use the same approach without Node. Velmire's
terrain tiles (`tools/velmire_terrain.py`) and animated title scene
(`tools/velmire_title.py`) are painted with it.
