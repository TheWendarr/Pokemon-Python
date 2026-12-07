"""The authoring kit: Python that generates a game folder.

    region   layouts -> tilesets and TMX maps (doors, terraces, stairs)
    looks    the tile catalogue and default legends
    canvas   draw layouts with blobs, paths and houses
    terrain, forest, props, chars, art, pixel   the painters
    story    the script DSL         music   MML -> songs.json
    newgame  pkmn-new-game

See docs/KIT.md. The engine never imports this package; game folders
are plain files either way.
"""
