"""Write a game's soundtrack as data: MML melodies, chord symbols and
generated accompaniment, compiled to the engine's songs.json.

A game keeps its songs in a `compose(M)` function (M is this module)
and builds them with

    from pkmn.kit import music
    music.build(compose, "games/mine/audio/songs.json", sys.argv[1:])

which understands `--check` (lengths and out-of-key notes only),
`--quiet` and `--wav DIR [song ...]` (also render WAVs). Velmire's
score (tools/velmire_score.py) is the worked example.

Melodies are written in a small MML dialect (below); harmony is written
as chord symbols, and the accompaniment (bass lines, arpeggios, pads,
comping, drums) is generated from the chords by the helpers here. The
engine's songbook synth (pkmn/game/audio.py, render_spec) plays the
result.

MML, as `mml(text, key)` reads it:
    o4        set octave (c4 = middle C)      < >   octave down / up
    l8        default length (4 = one beat, 8 = half a beat, 2. = 3 beats)
    c d+ e- f=    a note: + or # sharp, - flat, = natural (overrides key)
    c8 e4. g2 the length can follow the note; a dot adds half
    r         rest            &   tie the next note onto the last
    [ ... ]3  repeat the bracket 3 times
`key` gives the key signature ("Bb", "F#m", "C", ...).
"""
from __future__ import annotations

import json
import os
import re
import sys

# ── pitch ────────────────────────────────────────────────────────────
PC = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}
NAMES = ["c", "c#", "d", "d#", "e", "f", "f#", "g", "g#", "a", "a#", "b"]
SHARPS = "fcgdaeb"
FLATS = "beadgcf"
MAJOR_OF = {  # key name -> number of sharps (+) or flats (-)
    "C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6,
    "F": -1, "Bb": -2, "Eb": -3, "Ab": -4, "Db": -5, "Gb": -6,
    "Am": 0, "Em": 1, "Bm": 2, "F#m": 3, "C#m": 4, "G#m": 5,
    "Dm": -1, "Gm": -2, "Cm": -3, "Fm": -4, "Bbm": -5, "Ebm": -6,
}


def signature(key):
    n = MAJOR_OF[key]
    acc = {}
    for ch in (SHARPS[:n] if n > 0 else FLATS[:-n]):
        acc[ch] = 1 if n > 0 else -1
    return acc


def scale_pcs(key):
    sig = signature(key)
    return {(PC[c] + sig.get(c, 0)) % 12 for c in PC}


def name(m):
    return f"{NAMES[m % 12]}{m // 12 - 1}"


# ── MML ──────────────────────────────────────────────────────────────
_TOK = re.compile(r"\s*(\[|\]\d*|[<>&|]|[ol]\d+\.?|[a-gr][+#\-=]*\d*\.?)", re.I)


def mml(text, key="C", bar=None):
    """MML -> [(midi or 'r', beats)]. With `bar` (beats per bar), every
    '|' must fall on a bar line, so a miscounted bar fails loudly."""
    sig = signature(key)
    toks = []
    pos = 0
    while pos < len(text):
        m = _TOK.match(text, pos)
        if not m:
            if text[pos].isspace():
                pos += 1
                continue
            raise ValueError(f"bad MML at {text[pos:pos + 12]!r}")
        toks.append(m.group(1))
        pos = m.end()

    def expand(i):
        out = []
        while i < len(toks):
            t = toks[i]
            if t == "[":
                body, i = expand(i + 1)
                n = int(toks[i][1:] or 2)
                out += body * n
                i += 1
                continue
            if t.startswith("]"):
                return out, i
            out.append(t)
            i += 1
        return out, i
    flat, _ = expand(0)
    octave, length = 4, 1.0
    out, tie = [], False
    for t in flat:
        c = t[0].lower()
        if t == "|":
            if bar:
                total = sum(b for _, b in out)
                if abs(total / bar - round(total / bar)) > 1e-6:
                    raise ValueError(f"bar line at beat {total:g} (bar={bar}) in"
                                     f" {text[:40]!r}...")
            continue
        if t == "<":
            octave -= 1
        elif t == ">":
            octave += 1
        elif t == "&":
            tie = True
        elif c == "o" and len(t) > 1 and t[1].isdigit():
            octave = int(t[1:])
        elif c == "l":
            length = _len(t[1:])
        else:
            m = re.match(r"([a-gr])([+#\-=]*)(\d*\.?)", t, re.I)
            letter, accs, ln = m.group(1).lower(), m.group(2), m.group(3)
            beats = _len(ln) if ln else length
            if letter == "r":
                tok = "r"
            else:
                if "=" in accs:
                    shift = 0
                elif accs:
                    shift = accs.count("+") + accs.count("#") - accs.count("-")
                else:
                    shift = sig.get(letter, 0)
                tok = (octave + 1) * 12 + PC[letter] + shift
            if tie and out and (out[-1][0] == tok or tok == "r"):
                out[-1] = (out[-1][0], out[-1][1] + beats)
            else:
                out.append((tok, beats))
            tie = False
    return out


def _len(s):
    dot = s.endswith(".")
    n = int(s.rstrip(".") or 4)
    b = 4.0 / n
    return b * 1.5 if dot else b


def beats(seq):
    return sum(b for _, b in seq)


def transpose(seq, k):
    return [(t if t == "r" or isinstance(t, str) else t + k, b) for t, b in seq]


# ── chords ───────────────────────────────────────────────────────────
QUAL = {
    "": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10), "maj7": (0, 4, 7, 11),
    "m7": (0, 3, 7, 10), "sus4": (0, 5, 7), "sus2": (0, 2, 7),
    "dim": (0, 3, 6), "aug": (0, 4, 8), "add9": (0, 4, 7, 14),
    "m9": (0, 3, 7, 10, 14), "6": (0, 4, 7, 9), "m6": (0, 3, 7, 9),
    "dim7": (0, 3, 6, 9), "m7b5": (0, 3, 6, 10), "5": (0, 7),
}
_CH = re.compile(r"([A-G])([#b]?)([a-z0-9]*)(?:/([A-G])([#b]?))?$")


def chord(sym):
    """'F#m7/C#' -> (root pc, intervals, bass pc)."""
    m = _CH.match(sym)
    if not m:
        raise ValueError(f"bad chord {sym!r}")
    root = (PC[m.group(1).lower()] + {"#": 1, "b": -1, "": 0}[m.group(2)]) % 12
    q = QUAL[m.group(3)]
    bass_pc = root
    if m.group(4):
        bass_pc = (PC[m.group(4).lower()] + {"#": 1, "b": -1, "": 0}[m.group(5)]) % 12
    return root, q, bass_pc


def prog(text):
    """'Am:4 F:2 G:2' (beats default 4) -> [(sym, beats)]."""
    out = []
    for part in text.replace("|", " ").split():
        sym, _, b = part.partition(":")
        out.append((sym, float(b) if b else 4.0))
    return out


def tones(sym, octave):
    """Chord tones from the root in `octave` upward."""
    root, q, _ = chord(sym)
    base = (octave + 1) * 12 + root
    return [base + i for i in q]


def _bass_note(sym, octave):
    root, _, bpc = chord(sym)
    b = (octave + 1) * 12 + bpc
    return b


def fill(pattern, length):
    """Cycle (tok, beats) pattern to exactly `length` beats."""
    out, t = [], 0.0
    while t < length - 1e-9:
        for tok, b in pattern:
            if t >= length - 1e-9:
                break
            b = min(b, length - t)
            out.append((tok, b))
            t += b
    return out


# ── accompaniment ────────────────────────────────────────────────────
def bass(progression, style="root", octave=2):
    """Bass line from chords. Styles: root (held), pulse (8ths), octave
    (root/octave 8ths), fifth (root-fifth quarters), walk (root 3rd 5th
    approach), gallop (8th 16th 16th), sync (3+3+2 eighths), drone
    (held root, ignores slash), tumble (16th root runs)."""
    out = []
    chords = prog(progression) if isinstance(progression, str) else progression
    for i, (sym, b) in enumerate(chords):
        r = _bass_note(sym, octave)
        tt = tones(sym, octave)
        nxt = chords[(i + 1) % len(chords)][0]
        nr = _bass_note(nxt, octave)
        five = tt[2] if len(tt) > 2 else r + 7
        if five - r > 9:
            five -= 12
        if style == "root":
            out.append((r, b))
        elif style == "drone":
            out.append(((octave + 1) * 12 + chord(sym)[0], b))
        elif style == "pulse":
            out += fill([(r, 0.5)], b)
        elif style == "octave":
            out += fill([(r, 0.5), (r + 12, 0.5)], b)
        elif style == "fifth":
            out += fill([(r, 1), (five, 1)], b)
        elif style == "walk":
            third = tt[1]
            appr = nr - 1 if nr > r else nr + 1
            pat = [(r, 1), (third, 1), (five, 1), (appr, 1)]
            out += fill(pat, b) if b >= 4 else fill([(r, 1), (five, 1)], b)
        elif style == "gallop":
            out += fill([(r, 0.5), (r, 0.25), (r + 12, 0.25)], b)
        elif style == "sync":
            out += fill([(r, 1.5), (r, 1.5), (five, 1)], b)
        elif style == "waltz":
            out += fill([(r, 1), ("r", 1), (five, 1)], b)
        elif style == "tumble":
            out += fill([(r, 0.25), (r + 12, 0.25), (five, 0.25), (r + 12, 0.25)], b)
        elif style == "march":
            out += fill([(r, 1), (five - 12, 1)], b)
        else:
            raise ValueError(style)
    return out


def arp(progression, pattern=(0, 1, 2, 1), step=0.5, octave=4, rest=None):
    """Arpeggio. pattern indexes chord tones; indexes past the chord
    wrap up an octave. 'r' in the pattern is a rest."""
    out = []
    for sym, b in (prog(progression) if isinstance(progression, str) else progression):
        tt = tones(sym, octave)
        seq = []
        for p in pattern:
            if p == "r":
                seq.append(("r", step))
            else:
                seq.append((tt[p % len(tt)] + 12 * (p // len(tt)), step))
        out += fill(seq, b)
    return out


def _voice(sym, octave, prev, n=3):
    """Close voicing of the chord near the previous voicing."""
    root, q, _ = chord(sym)
    pcs = [(root + i) % 12 for i in q][:max(n, 3)]
    centre = sum(prev) / len(prev) if prev else (octave + 1) * 12 + 7
    best = None
    for inv in range(len(pcs)):
        base = (octave + 1) * 12
        notes = []
        for k, pc in enumerate(pcs[inv:] + pcs[:inv]):
            m = base + pc
            while notes and m <= notes[-1]:
                m += 12
            notes.append(m)
        for shift in (-12, 0, 12):
            cand = [m + shift for m in notes]
            score = abs(sum(cand) / len(cand) - centre)
            if best is None or score < best[0]:
                best = (score, cand)
    return best[1][:n]


def pad(progression, octave=4, n=3, rhythm=None):
    """Held chords ('c4+e4+g4' tokens), voice-led. `rhythm` is a list of
    beat lengths with negative numbers as rests, cycled per chord."""
    out, prev = [], None
    for sym, b in (prog(progression) if isinstance(progression, str) else progression):
        v = _voice(sym, octave, prev, n)
        prev = v
        tok = "+".join(name(m) for m in v)
        if rhythm:
            out += fill([(tok if x > 0 else "r", abs(x)) for x in rhythm], b)
        else:
            out.append((tok, b))
    return out


def drums(*bars, step=0.25):
    """Drum bars as strings, one char per `step`: K S H O C T t X P B or
    '.' for nothing."""
    out = []
    for bar in bars:
        for ch in bar.replace(" ", ""):
            if ch == ".":
                if out and out[-1][0] == "r":
                    out[-1] = ("r", out[-1][1] + step)
                else:
                    out.append(("r", step))
            else:
                out.append((ch, step))
    return out


def cat(*seqs):
    out = []
    for s in seqs:
        out += s
    return out


# ── tracks and songs ─────────────────────────────────────────────────
def T(inst, notes, vol=0.4, pan=0.5, **kw):
    tr = {"inst": inst, "vol": vol, "pan": pan, "notes": notes}
    tr.update(kw)
    return tr


def lead(inst, notes, vol=0.4, pan=0.5, chorus=6, **kw):
    """A lead plus a quiet detuned double, panned apart: thicker, like
    a GB lead run through the DS's echo."""
    a = T(inst, notes, vol, max(0.0, pan - 0.12), **kw)
    if not chorus:
        return [a]
    b = T(inst, notes, vol * 0.45, min(1.0, pan + 0.15), detune=chorus, **kw)
    return [a, b]


SONGS: dict = {}
META: dict = {}


def song(name, bpm, key, tracks, loop=True, melody=None, allow=()):
    """Register a song. Every track is repeated/trimmed to the longest
    track's length; `melody` (note list) is checked against `key`."""
    flat = []
    for t in tracks:
        flat += t if isinstance(t, list) else [t]
    length = max(beats(t["notes"]) for t in flat)
    for t in flat:
        n = t["notes"]
        if abs(beats(n) - length) > 1e-6:
            if length % beats(n) > 1e-6:
                raise ValueError(f"{name}: track {t['inst']} is {beats(n)} beats,"
                                 f" song is {length}")
            t["notes"] = fill(n, length)
    SONGS[name] = {"bpm": bpm, "loop": loop, "tracks": flat}
    META[name] = {"key": key, "melody": melody or [], "allow": set(allow)}


def encode(notes):
    parts = []
    for tok, b in notes:
        if isinstance(tok, int):
            tok = name(tok)
        bs = f"{b:g}"
        parts.append(f"{tok}:{bs}")
    return " ".join(parts)


def check():
    """Report song lengths and melody notes outside the key."""
    from pkmn.game.audio import song_seconds
    bad = 0
    for n, s in SONGS.items():
        secs = song_seconds({"bpm": s["bpm"], "tracks": [
            {"notes": t["notes"]} for t in s["tracks"]]})
        meta = META[n]
        pcs = scale_pcs(meta["key"]) | {
            PC[a[0]] + (1 if "#" in a[1:] else -1 if "b" in a[1:] else 0)
            for a in meta["allow"]}
        pcs = {p % 12 for p in pcs}
        off = [name(t) for t, _ in meta["melody"] if isinstance(t, int)
               and t % 12 not in pcs]
        flag = ""
        if s["loop"] and secs < 30:
            flag = "  <-- shorter than 30 s"
            bad += 1
        print(f"{n:22s} {secs:6.1f}s  {s['bpm']:3d} bpm  {meta['key']:4s}"
              f"{'  out of key: ' + ' '.join(sorted(set(off))) if off else ''}{flag}")
    return bad


def reset() -> None:
    """Forget every registered song (to build a second soundtrack)."""
    SONGS.clear()
    META.clear()


def songs_json() -> dict:
    """The registered songs in the engine's songs.json shape."""
    out = {"songs": {}}
    for n, s in SONGS.items():
        out["songs"][n] = {"bpm": s["bpm"], "loop": s["loop"], "tracks": [
            {**{k: v for k, v in t.items() if k != "notes"},
             "notes": encode(t["notes"])} for t in s["tracks"]]}
    return out


def build(compose, out_path: str, argv=()) -> int:
    """Run `compose(M)` and write `out_path` (see the module doc for the
    options in `argv`). Returns a process exit code."""
    argv = list(argv)
    reset()
    compose(sys.modules[__name__])
    if "--check" in argv:
        return 1 if check() else 0
    out = songs_json()
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"))
        f.write("\n")
    print(f"wrote {out_path}: {len(SONGS)} songs")
    if "--quiet" not in argv:
        check()
    if "--wav" in argv:
        render_wavs(argv[argv.index("--wav") + 1], out["songs"],
                    argv[argv.index("--wav") + 2:] or None)
    return 0


def render_wavs(d, songs, only=None):
    import wave

    import numpy as np

    from pkmn.game import audio
    os.makedirs(d, exist_ok=True)
    for n, s in songs.items():
        if only and n not in only:
            continue
        st = audio.render_spec(s, seed=sum(map(ord, n)))
        data = (np.clip(st, -1, 1) * 32767).astype("<i2")
        with wave.open(os.path.join(d, n + ".wav"), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(audio.RATE)
            w.writeframes(data.tobytes())
        print("rendered", n)

