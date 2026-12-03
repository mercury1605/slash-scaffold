#!/usr/bin/env python3
"""Render docs/demo/demo.gif from docs/demo/demo.json (Pillow, DejaVu Sans Mono).

demo.json is a condensed transcript of a REAL headless run:
    claude --plugin-dir . -p "/slash-scaffold:scaffold todo-api stack=fastapi arch=modular-monolith ..." --output-format stream-json
Each step names a tool call Claude actually made (paths shortened), and the final lines are from
Claude's real final report. Nothing is invented; long paths and repeated calls are shortened.

    python3 docs/demo/make_demo.py            # writes docs/demo/demo.gif
"""

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
W, H, PAD, LINE = 920, 540, 18, 22
BG, FG, DIM, GREEN, BLUE, YELLOW = "#0d1117", "#e6edf3", "#8b949e", "#3fb950", "#58a6ff", "#d29922"
FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 14)
BOLD = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 14)
MAX_LINES = (H - 2 * PAD - 30) // LINE


def frame(lines: list[tuple[str, str]], caption: str) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 28], fill="#161b22")
    for i, c in enumerate(("#ff5f56", "#ffbd2e", "#27c93f")):
        d.ellipse([12 + i * 20, 8, 22 + i * 20, 18], fill=c)
    d.text((W // 2 - 80, 6), "slash-scaffold: real run", font=FONT, fill=DIM)
    y = 28 + PAD
    for text, color in lines[-MAX_LINES:]:
        d.text((PAD, y), text, font=BOLD if color == BLUE else FONT, fill=color)
        y += LINE
    d.rectangle([0, H - 26, W, H], fill="#161b22")
    d.text((PAD, H - 21), caption, font=FONT, fill=YELLOW)
    return img


def main() -> None:
    data = json.loads((HERE / "demo.json").read_text(encoding="utf-8"))
    caption = data["caption"]
    lines: list[tuple[str, str]] = []
    frames: list[Image.Image] = []
    durations: list[int] = []

    def snap(ms: int) -> None:
        frames.append(frame(lines, caption))
        durations.append(ms)

    command = data["command"]
    lines.append(("$ claude", FG))
    snap(600)
    for i in range(0, len(command) + 1, 6):
        lines[-1:] = [("> " + command[:i] + "_", FG)]
        snap(60)
    lines[-1:] = [("> " + command, FG)]
    snap(500)
    for step in data["steps"]:
        lines.append(("● " + step["title"], BLUE))
        snap(700)
        for detail in step.get("details", []):
            lines.append(("  " + detail, DIM))
            snap(250)
        for ok in step.get("checks", []):
            lines.append(("  ✓ " + ok, GREEN))
            snap(380)
    lines.append(("", FG))
    for text in data["report"]:
        lines.append((text, FG))
        snap(260)
    snap(4500)
    pal = [f.convert("P", palette=Image.ADAPTIVE, colors=64) for f in frames]
    pal[0].save(HERE / "demo.gif", save_all=True, append_images=pal[1:], duration=durations, loop=0, optimize=True)
    print(f"wrote {HERE / 'demo.gif'}: {len(frames)} frames")


if __name__ == "__main__":
    main()
