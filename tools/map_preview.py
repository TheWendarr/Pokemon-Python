"""Render a game's outdoor maps to PNGs at native tile size, for review.

    python tools/map_preview.py examples/velmire OUT_DIR [map ...]

Composites every tile layer (first animation frame) and marks objects:
NPCs/trainers red, signs yellow, warps blue, triggers magenta."""
from __future__ import annotations

import os
import re
import sys
import xml.etree.ElementTree as ET

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

T = 16


def render(game_dir, name, marks=True):
    tree = ET.parse(f"{game_dir}/maps/{name}.tmx")
    root = tree.getroot()
    w, h = int(root.get("width")), int(root.get("height"))
    ts = root.find("tileset")
    tsx = ET.parse(os.path.join(f"{game_dir}/maps", ts.get("source"))).getroot()
    cols = int(tsx.get("columns"))
    sheet = pygame.image.load(os.path.join(game_dir, tsx.find("image").get("source")))
    out = pygame.Surface((w * T, h * T), pygame.SRCALPHA)
    for layer in root.findall("layer"):
        data = [int(v) for v in re.split(r"[,\s]+", layer.find("data").text.strip())]
        for i, gid in enumerate(data):
            if gid:
                g = gid - 1
                out.blit(sheet, ((i % w) * T, (i // w) * T),
                         ((g % cols) * T, (g // cols) * T, T, T))
    if marks:
        col = {"npc": (230, 40, 40), "trainer": (230, 40, 40), "sign": (240, 220, 40),
               "warp": (40, 120, 240), "trigger": (220, 40, 220), "spawn": (40, 230, 40)}
        for o in root.iter("object"):
            c = col.get(o.get("name"))
            if c:
                x, y = int(float(o.get("x"))), int(float(o.get("y")))
                pygame.draw.rect(out, c, (x + 5, y + 5, 6, 6))
    return out


def main():
    game_dir, out_dir, *names = sys.argv[1:]
    pygame.init()
    pygame.display.set_mode((1, 1))
    os.makedirs(out_dir, exist_ok=True)
    if not names:
        names = sorted(f[:-4] for f in os.listdir(f"{game_dir}/maps") if f.endswith(".tmx"))
    for n in names:
        img = render(game_dir, n)
        img = pygame.transform.scale(img, (img.get_width() * 2, img.get_height() * 2))
        pygame.image.save(img, f"{out_dir}/{n}.png")
    print("wrote", len(names), "previews to", out_dir)


if __name__ == "__main__":
    main()
