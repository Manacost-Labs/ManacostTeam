"""Build a layered Sirus square with the PSDTeam PhotoCraft bridge."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

SKILL = Path(__file__).resolve().parents[1]
ROOT = SKILL.parents[1]
FONT = SKILL / "assets/HSDisplay.otf"
if not FONT.exists():
    FONT = ROOT / "svg/hearthstone-svg-charts/assets/fonts/HSDisplay.otf"
if not (SKILL / "scripts/photocraft_bridge.py").exists():
    sys.path.insert(0, str(ROOT / "psd/scripts"))
import photocraft_bridge as bridge

SIZE = (1200, 1200)


def inputs(args):
    root = args.assets.expanduser().resolve()
    files = {"logo": args.logo or root / "logos/logo.98c_aosu.svg", "font": FONT}
    if args.scene:
        scene = (root / args.scene).resolve()
        if not scene.is_relative_to(root):
            raise ValueError("--scene must be inside the Sirus library")
        files["scene"] = scene
    else:
        files.update(sky=root / "main-video-bg.webp",
                     left=root / "design/soulseeker.DEpJHflq.webp",
                     right=root / "design/sirus.BWzFxFZp.webp")
    for path in files.values():
        if not path.is_file():
            raise FileNotFoundError(path)
    return files


def title_layer(text, width, center):
    from PIL import Image, ImageDraw, ImageFont

    for size in range(190, 47, -1):
        font = ImageFont.truetype(str(FONT), size)
        left, top, right, bottom = font.getbbox(text)
        if right - left <= width and bottom - top <= 119:
            break
    else:
        raise ValueError(f"Shorten title line: {text}")
    pos = (600 - (right + left) // 2, center - (bottom + top) // 2)
    result = Image.new("RGBA", SIZE)
    draw = ImageDraw.Draw(result)
    for offset, stroke, color in [(9, 9, "#060319"), (5, 6, "#652a16"), (0, 3, "#fff0ae")]:
        draw.text((pos[0], pos[1] + offset), text, font=font, fill=color,
                  stroke_width=stroke, stroke_fill=color)
    mask = Image.new("L", SIZE)
    ImageDraw.Draw(mask).text(pos, text, font=font, fill=255)
    colors = [(255, 253, 230), (255, 208, 89), (255, 155, 39)]
    for row in range(bottom - top):
        t = 2 * row / (bottom - top)
        i = int(t)
        color = tuple(round(a + (b - a) * (t - i))
                      for a, b in zip(colors[i], colors[i + 1]))
        y = pos[1] + top + row
        box = (0, y, 1200, y + 1)
        result.paste(color + (255,), box, mask.crop(box))
    return result


def layers(files, title, out):
    from PIL import Image, ImageDraw, ImageOps

    def place(key, xy):
        src = Image.open(files[key]).convert("RGBA")
        src.putalpha(src.getchannel("A").point(lambda k: min(255, k * 3)))
        canvas = Image.new("RGBA", SIZE)
        canvas.alpha_composite(src, xy)
        return canvas

    if "scene" in files:
        scene = ImageOps.fit(Image.open(files["scene"]).convert("RGB"), (1200, 900))
        base = Image.new("RGB", SIZE, "#060918")
        base.paste(scene)
        yield "Scene", base
    else:
        yield "Sky", place("sky", (-1050, -210))
        yield "Soulseeker", place("left", (-576, -32))
        mask = Image.new("L", SIZE)
        draw = ImageDraw.Draw(mask)
        for y in range(1200):
            x = round(624 - y * .14)
            draw.line((x + 60, y, 1200, y), fill=255)
            for u in range(-60, 60):
                draw.point((x + u, y), fill=round(255 * (u + 60) / 120))
        yield "Sirus", Image.composite(place("right", (-325, -31)), Image.new("RGBA", SIZE), mask)

    shade = Image.new("RGBA", SIZE)
    draw = ImageDraw.Draw(shade)
    for y in range(510, 1200):
        t = min(1, (y - 510) / 390)
        draw.line((0, y, 1199, y), fill=(6, 9, 24, round(255 * t*t*(3-2*t))))
    yield "Shade", shade
    logo = files["logo"]
    if logo.suffix.lower() == ".svg":
        png = out / "mark.png"
        if shutil.which("sips"):
            subprocess.run(["sips", "-s", "format", "png", "-Z", "340", logo, "--out", png], check=True)
        else:
            import cairosvg
            cairosvg.svg2png(url=str(logo), output_width=340, write_to=str(png))
        logo = png
    mark = Image.open(logo).convert("RGBA")
    mark.thumbnail((340, 144), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", SIZE)
    canvas.alpha_composite(mark, ((1200-mark.width)//2, 735-mark.height//2))
    yield "Logo", canvas
    layout = [(1060, 966)] if len(title) == 1 else [(1060, 889), (965, 1040)]
    for i, (text, (width, y)) in enumerate(zip(title, layout), 1):
        yield f"Title {i}", title_layer(text, width, y)


def build(files, title, out, cli):
    from PIL import Image

    out.mkdir(parents=True, exist_ok=False)
    steps = []
    names = []
    for name, image in layers(files, title, out):
        path = out / f"{name}.png"
        image.save(path)
        names.append(name)
        steps.extend([("file.placeEmbedded", dict(path=str(path), scale=100, fit=False,
                                                  smartObject=False, center=[600, 600])),
                      ("layer.setProps", {"name": name})])
    project = out / "cover.pcraft"
    command = bridge.build_run_argv(cli, input_file=None, new_spec=dict(width=1200, height=1200),
                                    steps=steps, out_path=project)
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
    for suffix in ("psd", "png"):
        subprocess.run([cli, "convert", project, out / f"cover.{suffix}"], check=True)
    info = json.loads(subprocess.check_output([cli, "info", out / "cover.psd"]))
    if not set(names).issubset({layer["name"] for layer in info["layers"]}):
        raise ValueError("Missing PSD layers")
    image = Image.open(out / "cover.png").convert("RGB")
    if image.size != SIZE or (info["width"], info["height"]) != SIZE:
        raise ValueError("Unexpected export dimensions")
    image.save(out / "cover.jpg", quality=96, subsampling=0)
    image.resize((260, 260), Image.Resampling.LANCZOS).save(out / "thumb.png")
    record = dict(title=title, files=files, layers=names)
    (out / "sources.json").write_text(json.dumps(record, default=str, ensure_ascii=False, indent=2),
                                      encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    default = Path.home() / "Documents/ManacostAssets/Sirus-assets"
    parser.add_argument("--assets", type=Path, default=os.getenv("SIRUS_ASSETS") or default)
    parser.add_argument("--scene", type=Path)
    parser.add_argument("--logo", type=Path)
    parser.add_argument("--title", nargs="+")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    title = [line.strip().upper() for line in args.title or []]
    if not args.check and (not args.out or not 1 <= len(title) <= 2 or not all(title)):
        parser.error("provide --out and one or two nonempty --title lines")
    try:
        files = inputs(args)
        cli = bridge.find_photocraft_cli()
        if args.check:
            print(json.dumps(dict(files=files, photocraft=cli), default=str, ensure_ascii=False))
            return
        if not cli:
            parser.error("PhotoCraft CLI missing")
        build(files, title, args.out.resolve(), cli)
    except (OSError, ValueError, ImportError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
