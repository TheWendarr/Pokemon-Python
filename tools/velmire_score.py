"""The Velmire score: every song in the game, composed for it.

Built by tools/velmire_music.py (the MML dialect is in pkmn/kit/music.py).
Velmire is a drowned, bell-haunted marsh country under a long night, so
the palette leans on bells, glassy echoes and minor modes, and lifts into
major keys where people have made a home: the harbour, the lighthouse,
the dawn. Each area gets its own key, metre, tempo and instrumentation.

Bar lines ('|') in the melodies are checked, so a miscounted bar fails
the build.
"""
from __future__ import annotations

ECHO = [0.75, 0.35, 0.28]          # dotted-eighth echo, the "DS" sheen
WIDE = [1.5, 0.45, 0.4]            # long, watery echo


def compose(M):
    mml, prog, bass, arp, pad, drums, cat, fill = (
        M.mml, M.prog, M.bass, M.arp, M.pad, M.drums, M.cat, M.fill)
    T, lead, song = M.T, M.lead, M.song

    def beat(main, bars, fills=None, every=None, bar_len=16):
        """`bars` bars of the 16th-note drum string `main`; `fills` maps
        bar numbers (1-based) to other strings; `every` = (n, string)
        swaps in a string on every n-th bar."""
        out = []
        for i in range(1, bars + 1):
            s = main
            if every and i % every[0] == 0:
                s = every[1]
            if fills and i in fills:
                s = fills[i]
            assert len(s.replace(" ", "")) == bar_len, s
            out.append(s)
        return drums(*out)

    def tolls(progression, every=1, octave=4, bar=4, idx=0):
        """A bell on the chord root at the start of every `every`-th bar."""
        out, i = [], 0
        for sym, b in prog(progression):
            n = int(round(b / bar)) or 1
            for k in range(n):
                tone = M.tones(sym, octave)[idx]
                out.append((tone if i % every == 0 else "r", min(bar, b)))
                i += 1
        return out

    # ─────────────────────────────────────────────────────────────────
    # TITLE: rain, a tolling bell, then the Long Quiet theme (D minor)
    # ─────────────────────────────────────────────────────────────────
    ch = ("Dm Dm Bb A "
          "Dm Bb F C Dm Bb Gm A "
          "Bb F Gm Dm Bb C A:2 A7:2 Dm")
    mel = mml("""
        r1 | r1 | r1 | r2 o4 a8 >c+8 e8 g8 |
        o5 d4. e8 f4 a4 | g8 f8 d2. | c4. d8 f4 a4 | g2. r4 |
        d4. e8 f4 a4 | >d4. c8 <b4 a4 | g4 b4 a8 g8 f8 e8 | a4. g8 f4 e4 |
        >d2 c4 <b4 | a2 f4 c4 | b4. a8 g4 b4 | a2. f4 |
        f4 g4 a4 b4 | >c4 d4 e4 c4 | d4 c+4 <a4 g4 | f4 e4 d2 |
    """, "Dm", 4)
    song("title", 88, "Dm", [
        lead("pulse50", mel, 0.36, vib=[0.22, 5.5, 0.3], echo=ECHO),
        T("bell", tolls(ch, 1, 4), 0.26, 0.4, echo=WIDE),
        T("organ", pad(ch, 4), 0.09, 0.6, vib=[0.08, 4, 0]),
        T("glass", cat([("r", 16)], arp(ch.split(" ", 4)[4], (0, 2, 4, 2, 1, 2, 4, 5), 0.5, 5)),
          0.1, 0.65, echo=ECHO),
        T("tri", cat(bass("Dm Dm Bb A", "root", 2),
                     bass("Dm Bb F C Dm Bb Gm A", "sync", 2),
                     bass("Bb F Gm Dm Bb C A:2 A7:2 Dm", "pulse", 2)), 0.42),
        T("drum", cat(beat("P.P.P.P.P.P.P.P.", 4),
                      beat("K.P.P.P.K.KPP.P.", 8),
                      beat("K.P.S.P.K.KPS.PP", 8, {8: "K.S.S.T.t.TtS.C."})), 0.3),
        T("drum", beat("B...............", 20), 0.22),
    ], melody=mel, allow=("c#",))

    # ─────────────────────────────────────────────────────────────────
    # MARGUERITE: the night ferry, a rocking barcarolle in 3/4 (A minor)
    # ─────────────────────────────────────────────────────────────────
    ch = ("Am:3 Em:3 Am:3 E:3 F:3 C:3 Dm:3 E:3 "
          "Am:3 Em:3 Am:3 E:3 F:3 G:3 C:3 E:3 "
          "F:3 G:3 Em:3 Am:3 Dm:3 Am:3 E:3 E7:3")
    mel = mml("""
        o5 e4. d8 c4 | o4 b4. a8 g4 | o4 a4 o5 c4 e4 | o5 g+2. |
        o5 a4. g8 f4 | o5 e4. d8 c4 | o5 d4 c4 o4 a4 | o4 b2 g+4 |
        o5 c4. d8 e4 | o5 g4. f8 e4 | o5 a4. g8 e4 | o5 e2 d4 |
        o5 c4. d8 e4 | o5 d4 g4 f4 | o5 e2. | o5 r4 e4 g+4 |
        o5 a4. g8 a4 | o5 b4. a8 g4 | o5 g4. f8 e4 | o5 e2 o4 a4 |
        o4 a4 o5 d4 f4 | o5 e4. d8 c4 | o4 b4. a8 g+4 | o4 b2 r4 |
    """, "Am", 3)
    song("marguerite", 100, "Am", [
        lead("organ", mel, 0.34, vib=[0.25, 5, 0.25], echo=ECHO, chorus=9),
        T("pluck", arp(ch, (0, 1, 2, 3, 2, 1), 0.5, 4), 0.16, 0.35),
        T("tri", bass(ch, "waltz", 2), 0.42),
        T("drum", beat("B.......P...", 24, bar_len=12), 0.2),
        T("drum", beat("C" + "." * 23, 12, bar_len=24), 0.07),
    ], melody=mel, allow=("g#",))

    # ─────────────────────────────────────────────────────────────────
    # FERROW'S LANDING: harbour home, lilting and warm (F major)
    # ─────────────────────────────────────────────────────────────────
    a = "F C/E Dm Bb F C/E Bb:2 C:2 F "
    ch = a + a + "Dm Am Bb F Gm Am Bb C"
    mel = mml("""
        o5 c4 f4 a4. g8 | g4 e4 c2 | d4 f4 a4 >c4< | b2. r4 |
        a8 g8 f8 g8 a4 >c4< | b8 a8 g8 a8 g4 e4 | f4 d4 e4 g4 | f2. r4 |
        c4 f4 a4. g8 | g4 >c4< b4 g4 | a4 f4 d4 f4 | d2 f2 |
        a8 b8 >c8 d8 c4< a4 | g8 a8 g8 f8 e4 c4 | d4 f4 e8 f8 g4 | f2 c4 <a4> |
        d4. e8 f4 d4 | e4. f8 e4 c4 | d4. e8 f4 b4 | a2. r4 |
        g4. a8 b4 g4 | e4 a4 >c4 e4< | >d4 c4< b4 a4 | g2 e4 c4 |
    """, "F", 4)
    song("ferrows_landing", 104, "F", [
        lead("pulse50", mel, 0.34, vib=[0.18, 5.5, 0.35], echo=ECHO, gate=0.92),
        T("pluck", arp(ch, (0, 2, 1, 2, 3, 2, 1, 2), 0.5, 4), 0.15, 0.62),
        T("tri", cat(bass(a + a, "fifth", 2),
                     bass("Dm Am Bb F Gm Am Bb C", "walk", 2)), 0.44),
        T("drum", beat("K...X...K.K.X...", 24), 0.3),
        T("drum", beat("..P...P...P...P.", 24), 0.22),
        T("glass", tolls(ch, 4, 5, idx=2), 0.1, 0.8, echo=WIDE),
    ], melody=mel)

    # ─────────────────────────────────────────────────────────────────
    # PEATWATER CAUSEWAY: the first road, a bouncy bog-trot (D dorian)
    # ─────────────────────────────────────────────────────────────────
    a = "Dm7 G Dm7 G Fmaj7 C/E Dm7 G "
    b = "Bb F/A Gm7 C Bb F/A Gm:2 A:2 Dm:2 G:2"
    ch = a + a + b
    mel = mml("""
        o5 d8 r8 d8 e8 f4 a4 | g8 f8 e8 d8 <b4 >d4 | c8 r8 c8 d8 e4 g4 | f8 e8 d8 e8 d2 |
        a4. g8 a4 >c4< | b4 g4 e4 c4 | d4 f8 e8 d4 c4 | d2 r4 <b8 >c8 |
        d8 r8 d8 e8 f4 a4 | b4 a8 g8 f4 d4 | a8 r8 a8 b8 >c4 d4 | d8 c8 <b8 a8 g2 |
        a4. g8 f4 e4 | g4. f8 e4 c4 | d4 e4 f4 a4 | g2. r4 |
        f4. g8 f4 d4 | c4. d8 c4 <a4> | d4. c8 <b-4 g4> | c2 e2 |
        f4. g8 a4 b-4 | >c4. d8 c4< a4 | b-4 a4 g4 c+4 | d4 a4 g4 f4 |
    """, "C", 4)
    song("peatwater_causeway", 138, "C", [
        lead("pulse25", mel, 0.34, echo=ECHO, gate=0.86, vib=[0.15, 6, 0.3]),
        T("pulse12", arp(ch, (0, 2, 1, 2), 0.25, 5), 0.09, 0.7),
        T("tri", bass(ch, "octave", 2), 0.44),
        T("drum", beat("K.H.S.H.K.KHS.H.", 24, {8: "K.H.S.H.T.t.TtS.",
                                                16: "K.H.S.H.T.t.TtS.",
                                                24: "K.S.S.STTttTtSSC"}), 0.34),
    ], melody=mel, allow=("bb", "c#"))

    # ─────────────────────────────────────────────────────────────────
    # MOSSGRAVE: the chapel town among the graves, a slow waltz (E minor)
    # ─────────────────────────────────────────────────────────────────
    ch = ("Em:3 C:3 Am:3 B7:3 Em:3 C:3 Am:3 B:3 "
          "G:3 D/F#:3 Em:3 Bm:3 C:3 G/B:3 Am:3 B7:3 "
          "Em:3 Am:3 D:3 G:3 C:3 Am:3 B:3 Em:3")
    mel = mml("""
        o5 b4 g4 e4 | e4. f8 g4 | a2 g4 | f2. |
        g4 f4 e4 | e4 g4 >c4< | b8 a8 g4 e4 | d+2. |
        d4 g4 b4 | a4. g8 f4 | g4. f8 e4 | f2 d4 |
        c4 e4 g4 | b4. a8 g4 | a4 e4 c4 | b2 a4 |
        g4. f8 e4 | e4 a4 >c4< | b8 a8 f4 d4 | g2. |
        e4. f8 g4 | a4. b8 >c4< | b4 a4 f4 | e2. |
    """, "Em", 3)
    song("mossgrave", 92, "Em", [
        lead("glass", mel, 0.4, echo=WIDE, chorus=0),
        T("wave", mel, 0.12, 0.7, detune=-1200 + 3, env=[0.03, 0.2, 0.5, 0.2]),
        T("organ", pad(ch, 4, rhythm=[-1, 1, 1]), 0.1, 0.4),
        T("tri", bass(ch, "root", 2), 0.4),
        T("bell", tolls(ch, 4, 4, bar=3), 0.22, 0.55, echo=WIDE),
        T("drum", beat("B...........", 24, bar_len=12), 0.16),
    ], melody=mel, allow=("d#",))

    # ─────────────────────────────────────────────────────────────────
    # GLOWCAP WOOD: luminous fungus, sparkling and strange (D lydian)
    # ─────────────────────────────────────────────────────────────────
    a = "D E/D D E/D Bm C#m D E "
    ch = a + a + "F#m E D C#m Bm C#m Dmaj7 E"
    mel = mml("""
        o5 f2 a2 | g2. e4 | f4 a4 >d4< c4 | b2. r4 |
        d4. c8 <b4> f4 | e2 g2 | a4. g8 f4 a4 | g2. r4 |
        f8 a8 >d8< a8 f8 a8 >d8 e8 | e2 d4 c4< | b4 a4 f4 a4 | g2. e4 |
        f4. e8 d4 f4 | e4. d8 c4 e4 | d4 f4 a4 >c4< | b1 |
        c2 <a4 >c4 | <b4 g4 e2> | f4. g8 a4 f4 | e2. r4 |
        d4 f4 b4 a4 | g4 e4 c4 e4 | f2 c2 | e2 g4 b4 |
    """, "A", 4)
    song("glowcap_wood", 108, "A", [
        lead("wave", mel, 0.36, vib=[0.3, 4.5, 0.4], echo=WIDE),
        T("glass", arp(ch, (0, 2, 4, 1, 3, 5, 4, 2), 0.25, 5), 0.09, 0.75,
          echo=ECHO),
        T("sine", pad(ch, 4), 0.1, 0.3),
        T("tri", bass(ch, "root", 2), 0.4),
        T("drum", beat("........P.......", 24, every=(2, "....t.......P.t.")), 0.24),
        T("drum", beat("K.........K.....", 24), 0.18),
    ], melody=mel)

    # ─────────────────────────────────────────────────────────────────
    # SALTREACH: the salt-works town, hammers and carts (G mixolydian)
    # ─────────────────────────────────────────────────────────────────
    ch = ("G F/G G F/G C G Am D "
          "G F C G Em Am C D "
          "Em C G D Em C D:2 F:2 G")
    mel = mml("""
        o4 g8 g8 b8 o5 d8 g4 d4 | o5 f4 e8 d8 c4 o4 a4 | o4 b4 g8 b8 o5 d4 g4 | o5 f8 g8 a8 g8 f4 d4 |
        o5 e4. d8 c4 e4 | o5 d4. c8 o4 b4 g4 | o4 a8 b8 o5 c8 d8 e4 c4 | o5 d2. r4 |
        o4 g8 g8 b8 o5 d8 g4 d4 | o5 c4 f4 a4 f4 | o5 g4. f8 e4 c4 | o5 d2 o4 b4 g4 |
        o4 b4. o5 c8 d4 e4 | o5 c4. d8 e4 a4 | o5 g4. f8 e4 d4 | o5 f+2. r4 |
        o5 e8 e8 g8 b8 a4 g4 | o5 g4 e4 c4 e4 | o5 d8 d8 g8 b8 a4 g4 | o5 f+2 a2 |
        o5 b4. a8 g4 e4 | o5 g4. f8 e4 c4 | o5 d4 f+4 f4 a4 | o5 g2. r4 |
    """, "C", 4)
    song("saltreach", 120, "C", [
        lead("pulse50", mel, 0.33, echo=ECHO, gate=0.9, vib=[0.15, 6, 0.35]),
        T("pulse12", pad(ch, 4, rhythm=[-0.5, 0.5]), 0.1, 0.65, gate=0.6),
        T("tri", bass(ch, "sync", 2), 0.46),
        T("drum", beat("K.H.S.HtK.K.S.Ht", 24, {24: "K.S.S.t.T.t.SSSC"}), 0.34),
        T("drum", beat("........X.......", 24, every=(2, "......X.X.......")), 0.16),
    ], melody=mel, allow=("f#",))

    # ─────────────────────────────────────────────────────────────────
    # SALT MINE: dripping dark, wide echoes (B minor)
    # ─────────────────────────────────────────────────────────────────
    ch = ("Bm Bm G F# Bm Em G F# "
          "Em Bm C G Em Bm G F#7")
    mel = mml("""
        o4 b2 r4 f4 | o5 d4. c8 o4 b2 | o4 r4 g4 b4 o5 d4 | o5 c2. r4 |
        o5 f2 e4 d4 | o5 e2. o4 b4 | o5 d4. e8 d4 o4 b4 | o4 a+2. r4 |
        o4 g4 b4 o5 e4 g4 | o5 f2 d2 | o5 e2 g4 c=4 | o5 d2. r4 |
        o5 g4. f8 e4 d4 | o5 f4 d4 o4 b4 f4 | o4 g4 b4 o5 d4 g4 | o5 f2 e4 c4 |
    """, "Bm", 4)
    song("salt_mine", 80, "Bm", [
        lead("wave", mel, 0.36, echo=WIDE, vib=[0.2, 4, 0.5], chorus=0),
        T("glass", arp(ch, (4, "r", "r", 2, "r", "r", "r", 5), 0.5, 5), 0.11,
          0.8, echo=WIDE),
        T("organ", pad(ch, 3), 0.07, 0.3),
        T("tri", bass(ch, "root", 1), 0.5),
        T("drum", beat("B...............", 16, every=(2, "................")), 0.25),
    ], melody=mel, allow=("a#", "c"))

    # ─────────────────────────────────────────────────────────────────
    # SALT MINE (DEEP): something below is breathing (C minor)
    # ─────────────────────────────────────────────────────────────────
    ch = ("Cm Ab Cm Db Cm Ab Bb G "
          "Fm Cm Db Ab Fm Cm Db G7")
    mel = mml("""
        o4 c2 r4 e4 | o4 e4 c4 o3 a2 | o4 g2 f8 e8 d8 c8 | o4 d-2. r4 |
        o4 c4 e4 g4 o5 c4 | o5 c4. o4 b8 a4 f4 | o4 d4 f4 b4 o5 d4 | o4 b=2 g2 |
        o4 a4. g8 f4 c4 | o4 e4. d8 c4 o3 g4 | o4 f4 a4 o5 d-4 c4 | o5 c2 o4 a2 |
        o4 a4 o5 c4 f4 e4 | o5 d4 c4 o4 g4 e4 | o4 f4 d-4 a4 f4 | o4 g4 b=4 o5 d4 f4 |
    """, "Cm", 4)
    song("salt_mine_deep", 96, "Cm", [
        lead("saw", mel, 0.24, vib=[0.3, 5, 0.3], echo=ECHO, chorus=7,
             env=[0.04, 0.2, 0.7, 0.1]),
        T("pulse12", pad(ch, 4, rhythm=[0.25, -0.25]), 0.06, 0.7, gate=0.5),
        T("tri", bass(ch, "pulse", 2), 0.46),
        T("drum", beat("K..K............", 16, every=(4, "K..K........t.T.")), 0.32),
        T("drum", beat("........S.......", 16), 0.12),
    ], melody=mel, allow=("db", "b", "d"))

    # ─────────────────────────────────────────────────────────────────
    # BRINEWHITE FLATS: endless white salt, wind, a long run (F# minor)
    # ─────────────────────────────────────────────────────────────────
    a = "F#m D A E F#m D E:2 C#7:2 F#m "
    ch = a + a + "D E C#m F#m D E A E " + "Bm C#m D E"
    mel = mml("""
        o5 c2 f4 a4 | o5 a4. g8 f4 d4 | o5 e2 c4 e4 | o5 b2. r4 |
        o5 a4. g8 f4 c4 | o5 d4 f4 a4 o6 d4 | o6 c4 o5 b4 g4 f=4 | o5 f2. r4 |
        o5 c8 f8 a8 o6 c8 o5 b4 a4 | o5 f8 a8 o6 d8 c8 o5 a4 f4 | o5 e8 a8 o6 c8 e8 d4 c4 | o5 b2 g4 e4 |
        o5 f4 a4 o6 c4 o5 a4 | o5 b4. a8 f4 d4 | o5 e4 g4 b4 f=4 | o5 f2. r4 |
        o5 a2 f4 a4 | o5 b2 g4 b4 | o6 c4. o5 b8 a4 g4 | o5 f2. r4 |
        o5 d4 f4 a4 o6 d4 | o6 e2 d4 c4 | o6 c4. o5 b8 a4 e4 | o5 e2. r4 |
        o5 d8 f8 b8 o6 d8 c4 o5 b4 | o5 e8 g8 o6 c8 e8 d4 c4 | o5 f8 a8 o6 d8 f8 e4 d4 | o6 e2 o5 b4 g4 |
    """, "F#m", 4)
    song("brinewhite_flats", 144, "F#m", [
        lead("pulse50", mel, 0.33, vib=[0.2, 5.5, 0.25], echo=ECHO),
        T("pulse12", arp(ch, (0, 1, 2, 1), 0.25, 4), 0.08, 0.7),
        T("tri", cat(bass(a + a, "pulse", 2),
                     bass("D E C#m F#m D E A E Bm C#m D E", "octave", 2)), 0.44),
        T("drum", beat("K.P.S.P.K.PPS.P.", 28, {1: "C.P.S.P.K.PPS.P.",
                                                17: "C.P.S.P.K.PPS.P.",
                                                28: "K.S.S.T.t.TtSSSS"}), 0.32),
    ], melody=mel, allow=("f",))

    # ─────────────────────────────────────────────────────────────────
    # LAMPLIGHT POINT: the lighthouse town, hopeful and bright (Bb major)
    # ─────────────────────────────────────────────────────────────────
    a = "Bb F/A Gm Eb Bb/F F Eb:2 F:2 Bb "
    ch = a + a + "Eb F Dm Gm Cm F Gm:2 F/A:2 Bb:2 F:2"
    mel = mml("""
        o5 d4 f4 b4. a8 | o5 a4 f4 c2 | o5 b4 a8 g8 d4 g4 | o5 g2. r4 |
        o5 f4 b4 o6 d4. c8 | o6 c4 o5 a4 f4 a4 | o5 g4 b4 a8 g8 f4 | o5 b2. r4 |
        o5 d8 e8 f8 g8 f4 b4 | o5 c8 d8 e8 f8 e4 c4 | o5 d4. e8 f4 g4 | o5 b2 g4 e4 |
        o5 f4. g8 f4 d4 | o5 c4. d8 e4 f4 | o5 g4 e4 a4 f4 | o5 b2. r4 |
        o5 g4. a8 b4 g4 | o5 a4. b8 o6 c4 o5 a4 | o5 f4. e8 d4 f4 | o5 g2. r4 |
        o5 e4. f8 g4 e4 | o5 f4. g8 a4 f4 | o5 b4 g4 a4 c4 | o5 d4 f4 e4 c4 |
    """, "Bb", 4)
    song("lamplight_point", 108, "Bb", [
        lead("pulse50", mel, 0.34, vib=[0.18, 5.5, 0.3], echo=ECHO),
        T("wave", pad(ch, 4, rhythm=[1.5, 1.5, 1]), 0.1, 0.35),
        T("tri", bass(ch, "walk", 2), 0.44),
        T("bell", tolls(ch, 2, 5, idx=2), 0.12, 0.75, echo=WIDE),
        T("drum", beat("K...S...K.K.S...", 24, {8: "K...S...K.S.S.SS",
                                                24: "K...S...T.t.TtSC"}), 0.3),
        T("drum", beat("..H...H...H...H.", 24), 0.2),
    ], melody=mel)

    # ─────────────────────────────────────────────────────────────────
    # TIDEWRACK SHORE: wrecks and breakers, a breezy surf run (D major)
    # ─────────────────────────────────────────────────────────────────
    a = "D G D A D G Em:2 A:2 D "
    ch = a + a + "Bm G D A Bm G Em A"
    mel = mml("""
        o5 a8 r8 f8 a8 o6 d4 o5 a4 | o5 b4 g8 b8 o6 d4 o5 b4 | o5 a8 r8 f8 a8 d4 f4 | o5 e2. r4 |
        o5 a8 r8 f8 a8 o6 d4 e4 | o6 d4 o5 b4 g4 b4 | o5 a4 g4 e4 c4 | o5 d2. r4 |
        o5 r8 f4 a8 r8 f4 d8 | o5 r8 g4 b8 r8 g4 d8 | o5 f4 a4 o6 d4. c8 | o5 b2 a4 e4 |
        o5 r8 f4 a8 r8 o6 d4 c8 | o5 b4 o6 d4 o5 b4 g4 | o5 g4 b4 a4 c4 | o5 d2 r2 |
        o5 f4. e8 d4 f4 | o5 g4. f8 e4 d4 | o5 f4. a8 o6 d4 o5 a4 | o5 c2. r4 |
        o5 b4. a8 f4 b4 | o5 g4. a8 b4 o6 d4 | o6 e4 d4 o5 b4 g4 | o5 a2 c4 e4 |
    """, "D", 4)
    song("tidewrack_shore", 150, "D", [
        lead("pulse25", mel, 0.34, echo=ECHO, gate=0.88),
        T("pluck", pad(ch, 4, rhythm=[-0.5, 0.5]), 0.13, 0.65),
        T("tri", bass(ch, "sync", 2), 0.46),
        T("drum", beat("K..HS.H.K.KHS.HH", 24, {1: "C..HS.H.K.KHS.HH",
                                                16: "K..HS.H.T.tTS.SS",
                                                24: "K..HS.H.TTttSSSS"}), 0.33),
    ], melody=mel)

    # ─────────────────────────────────────────────────────────────────
    # BELLWATER SOUND: open sea, far bells over the water (Eb, 3/4)
    # ─────────────────────────────────────────────────────────────────
    ch = ("Eb:3 Bb/D:3 Cm:3 Ab:3 Eb/Bb:3 Ab:3 Bb:3 Bb7:3 "
          "Eb:3 Bb/D:3 Cm:3 Gm:3 Ab:3 Eb/G:3 Fm:3 Bb:3 "
          "Cm:3 Gm:3 Ab:3 Eb:3 Fm:3 Cm:3 Ab:3 Bb:3 "
          "Ab:3 Bb:3 Gm:3 Cm:3 Ab:3 Bb:3 Eb:3 Eb:3")
    mel = mml("""
        o5 g4. a8 b4 | o5 f2 d4 | o5 e4. f8 g4 | o5 c2. |
        o5 b4. a8 g4 | o5 a4 o6 c4 o5 a4 | o5 f4. g8 a4 | o5 b2 r4 |
        o5 g4. a8 b4 | o6 d4. c8 o5 b4 | o6 c4 o5 g4 e4 | o5 d2 g4 |
        o5 c4 e4 a4 | o5 g4. f8 e4 | o5 f4 a4 o6 c4 | o5 b2. |
        o6 c4. o5 b8 g4 | o5 d4 g4 b4 | o6 c4. o5 b8 a4 | o5 g2. |
        o5 a4. g8 f4 | o5 e4. d8 c4 | o5 c4 e4 a4 | o5 b2 r4 |
        o6 c4 e4 c4 | o5 b4. a8 f4 | o5 g4 b4 o6 d4 | o6 c2 o5 g4 |
        o5 a4. b8 o6 c4 | o6 d4. c8 o5 b4 | o5 e4. f8 g4 | o5 e2. |
    """, "Eb", 3)
    song("bellwater_sound", 116, "Eb", [
        lead("pulse50", mel, 0.33, vib=[0.22, 5, 0.3], echo=ECHO),
        T("pluck", arp(ch, (0, 2, 4, 3, 2, 1), 0.5, 4), 0.14, 0.35),
        T("tri", bass(ch, "root", 2), 0.44),
        T("bell", tolls(ch, 4, 4, bar=3), 0.18, 0.85, echo=WIDE),
        T("drum", beat("K.....P.P.P.", 32, bar_len=12), 0.24),
        T("drum", beat("C" + "." * 47, 8, bar_len=48), 0.06),
    ], melody=mel)

    # ─────────────────────────────────────────────────────────────────
    # DROWNED CHAPEL: hymns under the water (C# minor)
    # ─────────────────────────────────────────────────────────────────
    ch = ("C#m A F#m G# C#m D C#m G#7 "
          "A E F#m C#m D A Bm G#")
    mel = mml("""
        o5 e2 g4 c4 | o5 c2. r4 | o4 a4 o5 c4 f4 e4 | o5 d2. r4 |
        o5 g4. f8 e4 c4 | o5 d=2 f4 a4 | o5 e2 c2 | o4 g2 o5 c=4 d4 |
        o5 c4. o4 b8 a4 o5 e4 | o5 e2 g4 b4 | o5 a2 f4 c4 | o5 e2. r4 |
        o5 d=4 f4 a4 d=4 | o5 c2 e2 | o5 d=4 f4 b4 a4 | o5 c=2. r4 |
    """, "C#m", 4)
    song("drowned_chapel", 72, "C#m", [
        lead("glass", mel, 0.42, echo=[1.5, 0.5, 0.45], chorus=0),
        T("organ", pad(ch, 3, 3), 0.1, 0.4, vib=[0.15, 3, 0]),
        T("bell", tolls(ch, 2, 3), 0.24, 0.6, vib=[0.12, 2, 0], echo=WIDE),
        T("sine", bass(ch, "root", 2), 0.4),
        T("drum", beat("B...............", 16, every=(4, "B.......T.......")), 0.2),
    ], melody=mel, allow=("c", "d"))

    # ─────────────────────────────────────────────────────────────────
    # THE BELFRY: the climb to the Dreaming Bell, in 7/8 (F minor)
    # ─────────────────────────────────────────────────────────────────
    ch = ("Fm:3.5 Db:3.5 Fm:3.5 C:3.5 Fm:3.5 Db:3.5 Bbm:3.5 C:3.5 "
          "Db:3.5 Eb:3.5 Cm:3.5 Fm:3.5 Db:3.5 Eb:3.5 C:3.5 C7:3.5 "
          "Bbm:3.5 Fm:3.5 Gb:3.5 Db:3.5 Bbm:3.5 C:3.5 Db:3.5 C:3.5")
    mel = mml("""
        o5 c4 f4 a4. | o5 a8 g8 f4 d4. | o5 c4 f4 a4. | o5 b=4 g4 e=4. |
        o5 a4 o6 c4 o5 a4. | o5 b4 a4 f4. | o5 d4 f4 b4. | o5 e=2 g4. |
        o5 f8 a8 o6 d8 c8 o5 b4. | o5 g8 b8 o6 e8 d8 c4. | o6 c4 o5 g4 e4. | o5 f2 a4. |
        o5 a8 b8 o6 c8 d8 c4. | o5 b8 o6 c8 d8 e8 d4. | o6 c4 o5 b=4 g4. | o5 e=2 b4. |
        o5 f4 d4 o4 b4. | o5 c4 o4 a4 f4. | o4 g-4 b4 o5 d4. | o5 f2 a4. |
        o5 b4 a4 f4. | o5 g4 e=4 c4. | o5 d4 f4 a4. | o4 g4 b=4 o5 c4. |
    """, "Fm", 3.5)
    song("belfry", 132, "Fm", [
        lead("pulse25", mel, 0.33, echo=ECHO, vib=[0.18, 6, 0.3]),
        T("pulse12", arp(ch, (0, 2, 1, 2, 0, 2, 1), 0.5, 4), 0.1, 0.7),
        T("bell", tolls(ch, 1, 4, bar=3.5), 0.18, 0.35, echo=WIDE),
        T("tri", bass(ch, "pulse", 2), 0.44),
        T("drum", beat("K.H.S.H.K.HKS.", 24, {8: "K.S.S.T.t.TtS.",
                                              16: "K.S.S.T.t.TtS.",
                                              24: "K.S.TTttTTSSSC"}, bar_len=14), 0.34),
    ], melody=mel, allow=("b", "e", "gb"))

    # ─────────────────────────────────────────────────────────────────
    # INTERIORS
    # ─────────────────────────────────────────────────────────────────
    ch = "C Am F G C Am Dm G F G Em Am F G C:2 G/B:2 C"
    mel = mml("""
        o4 g4 o5 c4 e4 g4 | o5 a4. g8 e4 c4 | o5 f4 a4 o6 c4 o5 a4 | o5 g2 d2 |
        o5 e4 g4 o6 c4 d4 | o6 e4. d8 c4 o5 a4 | o5 f4. e8 d4 f4 | o5 g2. r4 |
        o5 a4. g8 f4 a4 | o5 g4. f8 d4 g4 | o5 e4. f8 g4 b4 | o5 a2. r4 |
        o5 c4 f4 a4 o6 c4 | o6 d4. c8 o5 b4 g4 | o6 c4 o5 g4 d4 g4 | o5 e2 c2 |
    """, "C", 4)
    song("clinic", 92, "C", [
        lead("tri", mel, 0.42, vib=[0.15, 5, 0.3], echo=ECHO, chorus=0),
        T("glass", transpose_up(mel, 12), 0.08, 0.7, echo=WIDE),
        T("pluck", arp(ch, (0, 1, 2, 3), 0.5, 4), 0.13, 0.35),
        T("sine", bass(ch, "fifth", 2), 0.42),
        T("drum", beat("K.......K.......", 16), 0.18),
    ], melody=mel)

    ch = ("G C/G G D7 G C A7 D "
          "G B7 Em C G D/F# Em:2 A7:2 D "
          "C D Em:2 D:2 G")
    mel = mml("""
        o5 d8 b8 r8 b8 a8 g8 a8 b8 | o6 c4 o5 a4 e4 a4 | o5 g8 a8 b8 g8 d4 g4 | o5 f4 a4 o6 c4 o5 a4 |
        o5 b8 a8 b8 o6 c8 d4 o5 b4 | o6 c8 o5 b8 a8 g8 e4 c4 | o5 c+4 e4 g4 e4 | o5 d2. r4 |
        o5 d8 g8 b8 g8 d8 g8 b8 o6 d8 | o5 d+4 f4 a4 b4 | o5 g4. f8 e4 b4 | o5 a4 g4 e4 c4 |
        o5 b4. a8 g4 d4 | o5 a4. g8 f4 d4 | o5 e4 g4 c+4 e4 | o5 d4 f4 a4 r4 |
        o5 e8 g8 o6 c8 e8 d4 c4 | o5 b8 a8 b8 o6 c8 d4 o5 a4 | o5 g4 e4 f4 a4 | o5 g2. r4 |
    """, "G", 4)
    song("market", 128, "G", [
        lead("pulse50", mel, 0.33, gate=0.7, echo=ECHO),
        T("pulse25", pad(ch, 4, rhythm=[-1, 1]), 0.1, 0.7, gate=0.5),
        T("tri", bass(ch, "march", 2), 0.44),
        T("drum", beat("K...X...K...X...", 20), 0.28),
        T("drum", beat("..H...H...H...HH", 20), 0.18),
    ], melody=mel, allow=("c#", "d#"))

    ch = ("Bbm F Bbm F Gb Db Ebm:2 F:2 Bbm "
          "Gb Ab Db Bbm Ebm Ab F:2 F7:2 Bbm")
    mel = mml("""
        o5 f4. f8 f4 d4 | o5 c4. c8 c4 o4 a=4 | o4 b4. o5 c8 d4 f4 | o5 e=2 c2 |
        o5 d4. e8 f4 g4 | o5 a4. g8 f4 d4 | o5 e4 g4 f4 a=4 | o5 b2. r4 |
        o5 b4. a8 g4 d4 | o5 c4. o4 b8 a4 e4 | o4 f4. a8 o5 d4 f4 | o5 f2 d2 |
        o5 e4. f8 g4 b4 | o5 a4. g8 e4 c4 | o5 c4 f4 a=4 e4 | o5 d4 c4 o4 b2 |
    """, "Bbm", 4)
    song("bureau", 112, "Bbm", [
        lead("pulse25", mel, 0.33, gate=0.82, echo=ECHO),
        T("saw", pad(ch, 4, rhythm=[0.75, -0.25, 1, -2]), 0.08, 0.65),
        T("tri", bass(ch, "march", 2), 0.44),
        T("drum", beat("K...S.S.K...S.SS", 16, every=(4, "K...S.S.K.S.SSSS")), 0.3),
        T("drum", beat("..H...H...H...H.", 16), 0.16),
    ], melody=mel, allow=("a", "e"))

    ch = "Ab Db/Ab Ab Eb Fm Db Eb:2 Eb7:2 Ab Db Ab/C Bbm Eb"
    mel = mml("""
        o5 c2 e2 | o5 f2 a2 | o5 a4. g8 e4 c4 | o5 b2. r4 |
        o5 a2 o6 c2 | o5 b4. a8 f4 d4 | o5 e2 g4 d4 | o5 c2. r4 |
        o5 f4. g8 a4 f4 | o5 e4. f8 e4 c4 | o5 d4 f4 b4 a4 | o5 g2 b2 |
    """, "Ab", 4)
    song("chapel", 72, "Ab", [
        lead("organ", mel, 0.36, vib=[0.12, 4.5, 0.4], echo=WIDE, chorus=5),
        T("organ", pad(ch, 4, 4), 0.12, 0.45),
        T("organ", bass(ch, "root", 2), 0.24),
        T("bell", tolls(ch, 4, 4), 0.2, 0.6, echo=WIDE),
    ], melody=mel)

    ch = "C G/B Am Em F C/E Dm G Am Em F C Dm Am Bb:2 F:2 G"
    mel = mml("""
        o4 g4 o5 c4 e4 g4 | o5 g4. f8 d4 o4 b4 | o5 c4 e4 a4 e4 | o5 g2 e2 |
        o5 a4. g8 f4 c4 | o5 e4 g4 o6 c4 o5 g4 | o5 f4. e8 d4 a4 | o5 g2. r4 |
        o5 a4. b8 o6 c4 o5 a4 | o5 b4. a8 g4 e4 | o5 a4. g8 f4 a4 | o5 g2 e2 |
        o5 d4 f4 a4 o6 d4 | o6 c4 o5 a4 e4 c4 | o5 b-4 d4 c4 f4 | o5 d2 g2 |
    """, "C", 4)
    song("lighthouse", 104, "C", [
        lead("pulse50", mel, 0.32, vib=[0.15, 5.5, 0.3], echo=ECHO),
        T("pulse12", arp(ch, (0, 1, 2, 3), 0.25, 4), 0.08, 0.7),
        T("tri", bass(ch, "pulse", 2), 0.42),
        T("bell", tolls(ch, 4, 5), 0.14, 0.8, echo=WIDE),
        T("drum", beat("H.H.H.H.H.H.H.H.", 16, every=(2, "K.H.H.H.K.H.H.H.")), 0.22),
    ], melody=mel, allow=("bb",))

    # ─────────────────────────────────────────────────────────────────
    # BATTLES
    # ─────────────────────────────────────────────────────────────────
    ch = ("Em C D Em Em C B:2 B7:2 Em "
          "Em C D B Em C D:2 B:2 Em "
          "C D Bm Em C D B B7 "
          "Am Em Am Em C D Em:2 D:2 B")
    mel = mml("""
        o5 e8 b8 o6 e8 o5 b8 g4 e4 | o5 g8 e8 c8 e8 g4 o6 c4 | o5 a8 f8 d8 f8 a4 o6 d4 | o6 e2 o5 b4 r4 |
        o5 g4. a8 b4 g4 | o5 a4. g8 e4 c4 | o5 d+4 f4 a4 f4 | o5 e2. r4 |
        o5 b4 b8 a8 g4 e4 | o5 e4 e8 f=8 g4 o6 c4 | o6 d4 c8 o5 b8 a4 f4 | o5 d+2 f4 b4 |
        o5 b8 a8 g8 a8 b4 o6 e4 | o6 e8 d8 c8 o5 b8 a4 g4 | o5 f4 a4 d+4 f4 | o5 e2 r2 |
        o5 g4. e8 c4 e4 | o5 a4. f8 d4 f4 | o5 b4. a8 f4 d4 | o5 e2 g4 b4 |
        o6 c4. o5 b8 a4 g4 | o5 a4. g8 f4 d4 | o5 d+4 f4 b4 a4 | o5 f2 d+2 |
        o5 a8 a8 o6 c8 e8 d4 c4 | o5 b8 b8 o6 d8 e8 d4 o5 b4 | o6 c8 o5 a8 e8 a8 o6 c4 e4 | o6 d2 o5 b4 g4 |
        o5 g8 a8 g8 e8 c4 e4 | o5 f8 g8 a8 f8 d4 f4 | o5 e4 g4 f4 a4 | o5 b2 d+4 f4 |
    """, "Em", 4)
    song("battle_wild", 168, "Em", [
        lead("pulse25", mel, 0.33, echo=ECHO, gate=0.9),
        T("pulse12", arp(ch, (0, 2, 1, 2), 0.25, 4), 0.1, 0.7),
        T("tri", bass(ch, "octave", 2), 0.46),
        T("drum", beat("K.HKS.H.K.HKS.HH", 32, {1: "C.HKS.H.K.HKS.HH",
                                                16: "K.HKS.H.T.tTS.SS",
                                                17: "C.HKS.H.K.HKS.HH",
                                                32: "K.S.S.TTttTTSSSS"}), 0.36),
    ], melody=mel, allow=("d#", "f"))

    ch = ("Gm Eb F Gm Gm Eb F:2 D:2 Gm "
          "Gm Bb Eb D Gm Bb Cm:2 D:2 Gm "
          "Eb F Dm Gm Eb F D D7 "
          "Cm Gm Cm Gm Eb F D:2 Eb:2 D")
    mel = mml("""
        o5 g4 d4 g8 a8 b4 | o5 b8 a8 g4 e4 g4 | o5 a4 f4 c4 f4 | o5 g4. a8 b4 o6 d4 |
        o6 d8 c8 o5 b8 a8 g4 d4 | o5 e8 f8 g8 a8 b4 g4 | o5 a4 c4 f+4 a4 | o5 g2. r4 |
        o5 d8 g8 b8 o6 d8 c4 o5 b4 | o5 f8 b8 o6 d8 f8 e4 d4 | o6 c8 o5 b8 g8 e8 g4 b4 | o5 a2 f+4 d4 |
        o5 b4. a8 g4 d4 | o5 f4. g8 a4 b4 | o6 c4 e4 d4 o5 f+4 | o5 g2 r2 |
        o5 g8 g8 b8 g8 e4 g4 | o5 a8 a8 o6 c8 o5 a8 f4 a4 | o5 f8 f8 a8 f8 d4 f4 | o5 g4. a8 b4 g4 |
        o5 b4. a8 g4 e4 | o5 c4. d8 e=4 f4 | o5 f+4 a4 o6 d4 c4 | o5 a2 f+2 |
        o5 g8 e8 c8 e8 g4 o6 c4 | o5 b8 g8 d8 g8 b4 o6 d4 | o6 e8 d8 c8 o5 b8 a4 g4 | o5 b4 a4 g4 d4 |
        o5 e4. f8 g4 b4 | o5 a4. b8 o6 c4 o5 a4 | o5 f+4 a4 b4 g4 | o5 a2 f+4 d4 |
    """, "Gm", 4)
    song("battle_trainer", 176, "Gm", [
        lead("pulse50", mel, 0.32, echo=ECHO, gate=0.9),
        T("pulse12", arp(ch, (0, 1, 2, 3, 2, 1, 0, 2), 0.25, 4), 0.09, 0.72),
        T("tri", bass(ch, "gallop", 2), 0.46),
        T("drum", beat("K.H.S.HKK.H.S.HS", 32, {1: "C.H.S.HKK.H.S.HS",
                                                17: "C.H.S.HKK.H.S.HS",
                                                16: "K.H.S.HKT.t.TtSS",
                                                32: "K.S.S.TTttTTSSSS"}), 0.36),
    ], melody=mel, allow=("f#", "e"))

    ch = ("Dm Gm/D Dm A Dm Bb C F "
          "Gm Dm Bb A Dm Gm A A7 "
          "Bb C Am Dm Gm A Dm:2 A:2 Dm")
    mel = mml("""
        o5 d4 a4 f8 e8 d4 | o5 g4 b4 a8 g8 f4 | o5 a4 o6 d4 c8 o5 b8 a4 | o5 c+2 e2 |
        o5 f8 e8 d8 e8 f4 a4 | o5 b8 a8 g8 a8 b4 o6 d4 | o6 c8 o5 b8 a8 g8 e4 c4 | o5 f2. r4 |
        o5 g4. a8 b4 g4 | o5 a4. g8 f4 d4 | o5 d4 f4 b4 a4 | o5 a2 e2 |
        o6 d4. c8 o5 a4 f4 | o5 g4 b4 o6 d4 o5 b4 | o5 c+4 e4 a4 g4 | o5 e2 c+2 |
        o5 f8 g8 a8 b8 o6 c4 d4 | o6 e4 d4 c4 o5 g4 | o5 a8 b8 o6 c8 d8 e4 c4 | o6 d2 o5 a2 |
        o5 b4. a8 g4 d4 | o5 c+4. d8 e4 a4 | o5 f4 d4 e4 c+4 | o5 d2. r4 |
    """, "Dm", 4)
    song("battle_choir", 160, "Dm", [
        lead("organ", mel, 0.34, echo=ECHO, vib=[0.15, 5, 0.25], chorus=8),
        T("organ", pad(ch, 4, 4, rhythm=[0.5, -0.5, 0.5, -0.5, 1, -1]), 0.08, 0.35),
        T("bell", tolls(ch, 1, 5), 0.12, 0.7, echo=WIDE),
        T("tri", bass(ch, "octave", 2), 0.46),
        T("drum", beat("K.H.S.H.K.H.S.HS", 24, {1: "C.H.S.H.K.H.S.HS",
                                                12: "K.H.S.H.T.t.TtSS",
                                                24: "K.S.S.TTttTTSSSC"}), 0.34),
    ], melody=mel, allow=("c#",))

    ch = ("Cm Ab Bb Cm Cm Ab G G7 "
          "Fm Cm Ab G Cm Ab Bb Cm "
          "Fm G Cm Ab Fm G Ab:2 G:2 Cm")
    mel = mml("""
        o5 c4. c8 e4 g4 | o5 a4. g8 e4 c4 | o5 d4. d8 f4 b4 | o5 g2 e8 d8 c4 |
        o5 g4. g8 o6 c4 o5 g4 | o5 a4. g8 f4 e4 | o5 d4. o4 b=8 g4 b=4 | o5 d4 f4 g4 r4 |
        o5 c4. c8 f4 a4 | o5 g4. f8 e4 c4 | o5 e4. f8 g4 a4 | o5 b=2 g2 |
        o6 c4. o5 b8 g4 e4 | o5 a4. g8 e4 c4 | o5 d4. e8 f4 d4 | o5 c2. r4 |
        o5 f8 f8 a8 f8 o6 c4 o5 a4 | o5 g8 g8 b=8 g8 o6 d4 o5 b=4 | o6 c8 o5 b=8 o6 c8 d8 e4 c4 | o6 c4. o5 b8 a4 e4 |
        o5 f4. g8 a4 f4 | o5 g4. a8 b=4 g4 | o6 c4 o5 a4 b=4 d4 | o5 c2. r4 |
    """, "Cm", 4)
    song("battle_bureau", 172, "Cm", [
        lead("pulse50", mel, 0.32, gate=0.82, echo=ECHO),
        T("saw", pad(ch, 4, rhythm=[0.5, -0.5, 0.5, -0.5, 1, -1]), 0.07, 0.65),
        T("tri", bass(ch, "march", 2), 0.46),
        T("drum", beat("S.SSK.S.S.SSK.SS", 24, {1: "C.SSK.S.S.SSK.SS",
                                                12: "S.SSK.S.T.tTSSSS",
                                                24: "SSSSK.S.TTttSSSS"}), 0.3),
        T("drum", beat("K.......K.K.....", 24), 0.3),
    ], melody=mel, allow=("b",))

    a = "A E/G# F#m D A E D:2 E:2 A "
    ch = a + a + "F#m D A E F#m D Bm E " + "D E C#m F#m D E F#m:2 E:2 A"
    mel = mml("""
        o5 e8 a8 o6 c8 e8 d4 c4 | o5 b4. g8 e4 b4 | o5 a4. g8 f4 c4 | o5 d4 f4 a4 o6 d4 |
        o6 c8 o5 b8 a8 g8 a4 e4 | o5 g8 a8 b8 g8 e4 b4 | o5 a4 f4 g4 b4 | o5 a2. r4 |
        o5 a4. b8 o6 c4 e4 | o6 d4. c8 o5 b4 g4 | o5 a4. b8 o6 c4 o5 f4 | o5 f4 e4 d4 f4 |
        o5 e4 a4 o6 c4 e4 | o6 e4 d4 c4 o5 b4 | o5 a4 f4 b4 g4 | o5 a2 r2 |
        o5 c8 c8 f8 a8 g4 f4 | o5 d8 d8 f8 a8 o6 d4 o5 a4 | o5 e8 e8 a8 o6 c8 o5 b4 a4 | o5 g2 b2 |
        o5 a4. g8 f4 a4 | o5 f4. e8 d4 f4 | o5 d4 f4 b4 o6 d4 | o6 c4 o5 b4 g4 e4 |
        o5 f4. a8 o6 d4 c4 | o5 b4. g8 e4 b4 | o5 g4 e4 c4 g4 | o5 a2 f2 |
        o5 a4 o6 d4 f4 e4 | o6 d4 c4 o5 b4 g4 | o5 f4 a4 g4 b4 | o5 a2. r4 |
    """, "A", 4)
    song("battle_rival", 180, "A", [
        lead("pulse50", mel, 0.32, echo=ECHO, vib=[0.15, 6, 0.3]),
        T("pulse25", arp(ch, (0, 2, 1, 2), 0.25, 5), 0.08, 0.72),
        T("tri", bass(ch, "octave", 2), 0.46),
        T("drum", beat("K.H.S.HKK.H.S.H.", 32, {1: "C.H.S.HKK.H.S.H.",
                                                9: "C.H.S.HKK.H.S.H.",
                                                17: "C.H.S.HKK.H.S.H.",
                                                25: "C.H.S.HKK.H.S.H.",
                                                16: "K.H.S.HKT.t.TtSS",
                                                32: "K.S.S.TTttTTSSSS"}), 0.36),
    ], melody=mel)

    ch = ("Bm G Em F# Bm G A F# "
          "G A F#m Bm Em F# Bm:2 F#:2 Bm "
          "G A D Bm Em F# G:2 F#:2 Bm")
    mel = mml("""
        o5 b8 f8 d8 f8 b4 o6 d4 | o6 d8 c8 o5 b8 a8 g4 d4 | o5 e8 g8 b8 o6 e8 d4 o5 b4 | o5 a+2 c4 f4 |
        o5 b4. a8 f4 d4 | o5 g4. a8 b4 o6 d4 | o6 c4. o5 b8 a4 e4 | o5 f2 a+2 |
        o5 b8 b8 a8 g8 f4 g4 | o5 c8 c8 e8 a8 g4 e4 | o5 f8 a8 o6 c8 o5 a8 f4 c4 | o5 d2 b2 |
        o5 g4. f8 e4 b4 | o5 a+4. g=8 f4 c4 | o5 d4 f4 e4 c4 | o5 b2. r4 |
        o5 d8 g8 b8 o6 d8 c4 o5 b4 | o5 c8 e8 a8 o6 c8 o5 b4 a4 | o5 a8 f8 d8 f8 a4 o6 d4 | o6 d2 o5 b4 f4 |
        o5 g4. a8 b4 g4 | o5 a+4. b8 o6 c4 o5 a+4 | o5 b4 g4 f4 a+4 | o5 b2. r4 |
    """, "Bm", 4)
    song("battle_boss_minor", 164, "Bm", [
        lead("pulse25", mel, 0.33, echo=ECHO, vib=[0.15, 6, 0.3]),
        T("organ", pad(ch, 4, rhythm=[1, -0.5, 0.5, 1, -1]), 0.08, 0.35),
        T("bell", tolls(ch, 2, 5), 0.1, 0.75, echo=WIDE),
        T("tri", bass(ch, "gallop", 2), 0.46),
        T("drum", beat("K.HKS.H.K.HKS.H.", 24, {1: "C.HKS.H.K.HKS.H.",
                                                13: "C.HKS.H.K.HKS.H.",
                                                12: "K.HKS.H.T.tTSSSS",
                                                24: "K.S.S.TTttTTSSSS"}), 0.36),
    ], melody=mel, allow=("a#",))

    ch = ("Fm Db Eb Fm Fm Db C:2 C7:2 Fm "
          "Fm Ab Db C Fm Ab Bbm:2 C:2 Fm "
          "Db Eb Cm Fm Db Eb C C7 "
          "Bbm Fm Bbm Fm Db Eb C:2 Db:2 C")
    mel = mml("""
        o5 f8 c8 f8 a8 o6 c4 o5 a4 | o5 b8 a8 f8 d8 f4 a4 | o5 g8 e8 b8 g8 o6 e4 d4 | o6 c2 o5 f4 r4 |
        o5 a4. g8 f4 c4 | o5 d4. e8 f4 a4 | o5 g4 e=4 b4 g4 | o5 f2. r4 |
        o5 c4 f4 a4 o6 c4 | o6 e4. d8 c4 o5 a4 | o5 f4. g8 a4 f4 | o5 e=2 g2 |
        o6 c8 o5 b8 a8 g8 f4 c4 | o5 e8 f8 g8 a8 o6 c4 o5 a4 | o5 b4 d4 e=4 g4 | o5 f2 r2 |
        o5 a4. b8 a4 f4 | o5 g4. a8 g4 e4 | o5 e4. f8 g4 o6 c4 | o5 a2 f2 |
        o5 f8 a8 o6 d8 f8 e4 d4 | o6 e8 d8 c8 o5 b8 g4 e4 | o5 e=4 g4 o6 c4 o5 b4 | o5 g2 e=2 |
        o5 f4 d4 o4 b4 o5 d4 | o5 c4 o4 a4 f4 a4 | o5 d4 f4 b4 o6 d4 | o6 c2 o5 a2 |
        o5 a8 a8 b8 a8 f4 d4 | o5 b8 b8 o6 c8 o5 b8 g4 e4 | o5 g4 e=4 f4 a4 | o5 g2 e=4 c4 |
    """, "Fm", 4)
    song("battle_boss_medium", 176, "Fm", [
        lead("saw", mel, 0.24, echo=ECHO, vib=[0.15, 6, 0.3], chorus=8,
             env=[0.005, 0.1, 0.75, 0.05]),
        T("pulse25", mel, 0.16, 0.35),
        T("pulse12", arp(ch, (0, 2, 1, 2, 3, 2, 1, 2), 0.25, 4), 0.08, 0.72),
        T("tri", bass(ch, "tumble", 2), 0.44),
        T("drum", beat("K.HSK.HSKKHSK.SS", 32, {1: "C.HSK.HSKKHSK.SS",
                                                17: "C.HSK.HSKKHSK.SS",
                                                16: "K.HSK.HST.tTSSSS",
                                                32: "K.S.STTTTttttSSC"}), 0.36),
    ], melody=mel, allow=("e",))

    ch = ("Ebm Cb Abm Bb Ebm Cb Ab:2 Bb:2 Ebm "
          "Ebm Gb Db Bb Ebm Gb Cb:2 Bb:2 Ebm "
          "Cb Db Bbm Ebm Cb Db Bb Bb7 "
          "Abm Ebm Abm Ebm Cb Db Bb:2 Cb:2 Bb")
    mel = mml("""
        o5 e4 b4 g8 f8 e4 | o5 g4 b4 e8 f8 g4 | o5 a4 o6 c4 o5 b8 a8 g4 | o5 f2 d=2 |
        o5 b8 a8 g8 f8 e4 b4 | o5 g8 f8 e8 d8 c4 e4 | o5 c=4 e4 d=4 f4 | o5 e2. r4 |
        o5 g4. f8 e4 b4 | o5 b4. a8 g4 d4 | o5 f4. g8 a4 f4 | o5 d=4 f4 b4 o6 d=4 |
        o6 e8 d8 o5 b8 a8 g4 e4 | o5 g8 a8 b8 o6 d8 c4 o5 b4 | o5 g4 e4 d=4 f4 | o5 e2 r2 |
        o5 e8 e8 g8 b8 a4 g4 | o5 f8 f8 a8 o6 d8 c4 o5 a4 | o5 d8 d8 f8 b8 a4 f4 | o5 e4. f8 g4 b4 |
        o6 e4. d8 c4 o5 g4 | o6 d4. c8 o5 a4 f4 | o5 d=4 f4 b4 a=4 | o5 b2 a4 f4 |
        o4 a4 o5 c4 e4 c4 | o4 b4 g4 e4 g4 | o4 a8 b8 o5 c8 d8 e4 g4 | o5 b2 g2 |
        o5 g8 g8 b8 g8 e4 c4 | o5 a8 a8 o6 c8 o5 a8 f4 d4 | o5 d=4 f4 g4 e4 | o5 f2 d=4 o4 b4 |
    """, "Ebm", 4)
    song("battle_boss_major", 184, "Ebm", [
        lead("organ", mel, 0.3, echo=ECHO, vib=[0.15, 6, 0.25], chorus=10),
        T("saw", mel, 0.12, 0.4, detune=-1200, env=[0.005, 0.1, 0.7, 0.05]),
        T("organ", pad(ch, 4, 4, rhythm=[0.5, -0.5, 0.5, -0.5, 1, -1]), 0.08, 0.3),
        T("bell", tolls(ch, 2, 4), 0.16, 0.7, echo=WIDE),
        T("saw", bass(ch, "octave", 1), 0.16, 0.5, env=[0.003, 0.08, 0.6, 0.03]),
        T("tri", bass(ch, "octave", 2), 0.4),
        T("drum", beat("K.HSK.HSK.HSKKSS", 32, {1: "C.HSK.HSK.HSKKSS",
                                                9: "C.HSK.HSK.HSKKSS",
                                                17: "C.HSK.HSK.HSKKSS",
                                                25: "C.HSK.HSK.HSKKSS",
                                                16: "K.HSK.HST.tTSSSS",
                                                32: "KSKSTTTTttttSSSC"}), 0.38),
    ], melody=mel, allow=("c", "d", "a"))

    ch = ("Dm Bb/D Dm A/C# Dm Bb Gm A "
          "Dm F C Gm Bb F/A Gm:2 A:2 Dm "
          "Gm Dm Bb F Gm Dm Eb A7 "
          "Bb C Am Dm Bb C A:2 Bb:2 A")
    mel = mml("""
        o5 d2 a2 | o5 b2. a4 | o5 f4 e4 d4 a4 | o5 c+2. e4 |
        o5 d8 e8 f8 g8 a4 o6 d4 | o6 d8 c8 o5 b8 a8 b4 f4 | o5 g4. a8 b4 o6 d4 | o6 c+2 o5 a2 |
        o6 d4 o5 a4 f4 d4 | o5 c4 f4 a4 o6 c4 | o6 e4. d8 c4 o5 g4 | o5 b2 g2 |
        o5 f8 g8 a8 b8 o6 c4 d4 | o6 c4. o5 a8 f4 c4 | o5 d4 g4 c+4 e4 | o5 d2. r4 |
        o5 b8 b8 a8 g8 d4 g4 | o5 a8 a8 g8 f8 d4 a4 | o6 d8 d8 c8 o5 b8 f4 b4 | o6 c2 o5 a2 |
        o5 g8 b8 o6 d8 c8 o5 b4 g4 | o5 f8 a8 o6 d8 c8 o5 a4 f4 | o5 e-4 g4 b4 o6 e-4 | o6 c+4 o5 a4 g4 e4 |
        o5 d4 f4 b4 a4 | o5 c4 e4 g4 o6 c4 | o5 e4. a8 o6 c4 e4 | o6 d2 o5 a2 |
        o5 b4. a8 f4 d4 | o5 e4. g8 o6 c4 o5 g4 | o5 c+4 e4 d4 f4 | o5 e2 c+2 |
    """, "Dm", 4)
    half = "K.......S......."
    full = "K.HSK.HSK.HSKKSS"
    song("battle_final", 150, "Dm", [
        lead("saw", mel, 0.24, echo=ECHO, vib=[0.2, 5.5, 0.25], chorus=9,
             env=[0.01, 0.1, 0.8, 0.06]),
        T("pulse50", mel, 0.14, 0.6, detune=-1200, gate=0.9),
        T("bell", arp(ch, (0, "r"), 2, 3), 0.26, 0.45, echo=WIDE),
        T("organ", pad(ch, 4, 4), 0.09, 0.3, vib=[0.1, 4, 0]),
        T("pulse12", cat([("r", 32)], arp(ch.split(" ", 8)[8], (0, 1, 2, 3, 2, 1), 0.25, 5)),
          0.07, 0.75),
        T("tri", cat(bass("Dm Bb/D Dm A/C# Dm Bb Gm A", "root", 2),
                     bass(ch.split(" ", 8)[8], "octave", 2)), 0.46),
        T("drum", cat(beat(half, 8, {1: "C.......S.......", 8: "K.......S.T.t.TS"}),
                      beat(full, 24, {1: "C.HSK.HSK.HSKKSS",
                                      9: "C.HSK.HSK.HSKKSS",
                                      17: "C.HSK.HSK.HSKKSS",
                                      24: "KSKSTTTTttttSSSC"})), 0.38),
    ], melody=mel, allow=("c#", "eb"))

    # ─────────────────────────────────────────────────────────────────
    # JINGLES (one-shot)
    # ─────────────────────────────────────────────────────────────────
    ch = "G G C:2 D:2 G C D C G"
    mel = mml("""
        o5 d8 d8 d8 g4. r4 | o5 b8 b8 b8 o6 d4. r4 | o6 c8 o5 b8 a8 g8 a4 f4 | o5 g2. r4 |
        o5 e4 g4 o6 c4 o5 g4 | o5 f4 a4 o6 d4 o5 a4 | o5 e4 g4 o6 c4 e4 | o6 d2 o5 b4 g4 |
    """, "G", 4)
    song("victory_wild", 132, "G", [
        lead("pulse50", mel, 0.36, echo=ECHO),
        T("pulse25", arp(ch, (0, 1, 2, 1), 0.5, 4), 0.12, 0.7),
        T("tri", bass(ch, "fifth", 2), 0.44),
        T("drum", beat("K...S...K.K.S...", 8, {1: "C.......K.K.S...",
                                               4: "K.S.S.SSC......."}), 0.26),
    ], loop=False, melody=mel)

    ch = "C F G C Am F G7 C"
    mel = mml("""
        o5 c8 e8 g8 o6 c8 r8 o5 g8 o6 c4 | o6 c8 o5 a8 f8 a8 o6 c4 f4 | o6 e8 d8 c8 o5 b8 a4 b4 | o6 c2. r4 |
        o5 e4. a8 o6 c4 o5 a4 | o5 f4. a8 o6 c4 o5 a4 | o5 g4 b4 o6 d4 f4 | o6 e2 c2 |
    """, "C", 4)
    song("victory_trainer", 144, "C", [
        lead("pulse50", mel, 0.36, echo=ECHO),
        T("pulse12", arp(ch, (0, 2, 1, 2), 0.25, 4), 0.09, 0.7),
        T("tri", bass(ch, "octave", 2), 0.44),
        T("drum", beat("K.H.S.H.K.HKS.H.", 8, {1: "C.H.S.H.K.HKS.H.",
                                               8: "K.S.S.S.C......."}), 0.3),
    ], loop=False, melody=mel)

    ch = "Bb Eb F Bb Gm Eb F Bb"
    mel = mml("""
        o5 f4. f8 b4 o6 d4 | o6 e4. d8 c4 o5 b4 | o6 c4 o5 a4 f4 a4 | o5 b2. r4 |
        o5 d4 g4 b4 o6 d4 | o6 e4. d8 c4 o5 g4 | o5 a4 o6 c4 f4 e4 | o6 d1 |
    """, "Bb", 4)
    song("victory_boss", 112, "Bb", [
        lead("organ", mel, 0.34, echo=WIDE, vib=[0.15, 5, 0.3], chorus=8),
        T("pulse50", mel, 0.14, 0.7, detune=-1200),
        T("organ", pad(ch, 4, 4), 0.1, 0.35),
        T("bell", tolls(ch, 2, 4), 0.2, 0.6, echo=WIDE),
        T("tri", bass(ch, "root", 2), 0.44),
        T("drum", beat("K...S...K...S...", 8, {1: "C...S...K...S...",
                                               8: "C..............."}), 0.28),
    ], loop=False, melody=mel)

    mel = mml("o5 e8 g8 o6 c8 o5 b8 o6 d4 c4 | o6 e2 c2 |", "C", 4)
    song("heal", 120, "C", [
        T("tri", mel, 0.44, 0.5),
        T("glass", mel, 0.18, 0.7, echo=ECHO),
        T("pluck", arp("C:2 G:2 C:4", (0, 1, 2, 3), 0.25, 4), 0.1, 0.3),
    ], loop=False, melody=mel)

    # ─────────────────────────────────────────────────────────────────
    # DAWN: the Long Quiet ends; the title theme comes home in D major
    # ─────────────────────────────────────────────────────────────────
    ch = "D G A Bm D G Em A G A F#m Bm G A D:2 A:2 D"
    mel = mml("""
        o5 d4. e8 f4 a4 | o5 g8 f8 d2. | o5 c4. d8 e4 a4 | o5 f2. r4 |
        o5 d4. e8 f4 a4 | o6 d4. c8 o5 b4 a4 | o5 g4 b4 a8 g8 f8 e8 | o5 a2. r4 |
        o6 d2 c4 o5 b4 | o5 a2 e4 c4 | o5 f4. e8 c4 f4 | o5 d2. f4 |
        o5 g4 a4 b4 o6 c4 | o6 d4 e4 c4 o5 a4 | o6 d4 c4 o5 b4 a4 | o5 f4 e4 d2 |
    """, "D", 4)
    song("dawn", 84, "D", [
        lead("pulse50", mel, 0.34, vib=[0.18, 5, 0.3], echo=WIDE),
        T("glass", arp(ch, (0, 2, 4, 2, 1, 2, 4, 5), 0.5, 5), 0.1, 0.7, echo=ECHO),
        T("organ", pad(ch, 4), 0.1, 0.35),
        T("bell", tolls(ch, 4, 5, idx=1), 0.16, 0.6, echo=WIDE),
        T("tri", bass(ch, "sync", 2), 0.42),
        T("drum", beat("K.P.P.P.K.KPP.P.", 16, {16: "K.P.S.P.T.t.TtSC"}), 0.24),
    ], melody=mel)


def transpose_up(seq, k):
    return [(t + k if isinstance(t, int) else t, b) for t, b in seq]
