#!/usr/bin/env python3
"""Headless bridge to PhotoCraft CLI (photocraft-cli) for Manacost PSDTeam."""

from __future__ import annotations

import argparse
import collections
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

DEFAULT_CLI_CANDIDATES = (
    Path(r"C:\Program Files\PhotoCraft\photocraft-cli.exe"),
    Path("/Applications/PhotoCraft.app/Contents/MacOS/photocraft-cli"),
    Path.home() / ".local" / "bin" / "photocraft-cli",
    Path("/usr/local/bin/photocraft-cli"),
)


def find_photocraft_cli(explicit: str | None = None) -> Path | None:
    """Locate photocraft-cli binary across explicit path, env, PATH, and standard bundles."""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    env_cli = os.environ.get("PHOTOCRAFT_CLI", "").strip()
    if env_cli:
        candidates.append(Path(env_cli))
    on_path = shutil.which("photocraft-cli")
    if on_path:
        candidates.append(Path(on_path))
    candidates.extend(DEFAULT_CLI_CANDIDATES)
    for path in candidates:
        if path.is_file():
            return path
    return None


def _run_cli(cli: Path, args: list[str], *, timeout: int = 180) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(cli), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def summarize_layer_tree(layers: list[dict[str, Any]], depth: int = 0) -> list[dict[str, Any]]:
    """Flatten a PhotoCraft `info` layer hierarchy into readable summary rows."""
    rows: list[dict[str, Any]] = []
    for layer in layers:
        rows.append(
            {
                "depth": depth,
                "id": layer.get("id"),
                "name": layer.get("name", ""),
                "kind": layer.get("kind") or layer.get("type") or "unknown",
                "visible": bool(layer.get("visible", True)),
                "blend": layer.get("blend_mode") or layer.get("blendMode") or "Normal",
                "opacity": layer.get("opacity", 1.0),
                "has_mask": bool(layer.get("mask") or layer.get("has_mask") or layer.get("layer_mask")),
                "clipped": bool(layer.get("clipping") or layer.get("clipped")),
                "has_fx": bool(layer.get("effects") or layer.get("layer_styles") or layer.get("styles")),
            }
        )
        children = layer.get("children") or []
        if isinstance(children, list) and children:
            rows.extend(summarize_layer_tree(children, depth + 1))
    return rows


def build_cutout_steps(
    *,
    remove_colors: list[str] | None = None,
    fuzziness: int = 75,
    protect_rect: tuple[int, int, int, int] | None = None,
    protect_ellipse: bool = True,
    expand_px: int = 2,
    feather_px: float = 1.5,
    flip_horizontal: bool = False,
) -> list[tuple[str, dict[str, Any]]]:
    """Build deterministic PhotoCraft command sequence for non-destructive cutout."""
    steps: list[tuple[str, dict[str, Any]]] = [
        ("layer.removeBackground", {"refine": True}),
    ]
    clean_colors = [c.strip() for c in (remove_colors or []) if c.strip()]
    if clean_colors:
        steps.append(
            (
                "select.colorRange",
                {
                    "select": "sampledColors",
                    "colors": clean_colors,
                    "fuzziness": max(0, min(200, int(fuzziness))),
                    "sampleAllLayers": False,
                },
            )
        )
        if protect_rect is not None:
            x, y, w, h = protect_rect
            steps.append(
                (
                    "select.rect",
                    {
                        "x": int(x),
                        "y": int(y),
                        "width": int(w),
                        "height": int(h),
                        "mode": "subtract",
                        "ellipse": bool(protect_ellipse),
                    },
                )
            )
        if expand_px > 0:
            steps.append(("select.modify.expand", {"radius": int(expand_px)}))
        if feather_px > 0:
            steps.append(("select.modify.feather", {"radius": float(feather_px)}))
        # Always fill mask black explicitly (never edit.clear which depends on bg swatch)
        steps.append(
            (
                "edit.fill",
                {"contents": "black", "opacity": 100, "target": "mask"},
            )
        )
        steps.append(("select.deselect", {}))
    if flip_horizontal:
        # Single flip flips both pixels and linked layer mask together
        steps.append(("edit.transform.flipHorizontal", {}))
    return steps


def clean_cutout_alpha(
    path: Path,
    *,
    min_island_ratio: float = 0.015,
    erode_px: int = 1,
    decontaminate: bool = True,
) -> dict[str, Any]:
    """Remove detached background islands and decontaminate colored edge fringe on a cutout PNG."""
    try:
        from PIL import Image, ImageFilter
    except ImportError as exc:
        raise RuntimeError("clean_cutout_alpha requires Pillow (PIL)") from exc

    with Image.open(path) as im:
        rgba = im.convert("RGBA")
    w, h = rgba.size
    px = rgba.load()

    # 1. Connected-component pruning of detached debris islands
    islands_removed = 0
    pixels_pruned = 0
    if min_island_ratio > 0:
        visited = bytearray(w * h)
        components: list[list[tuple[int, int]]] = []
        for y in range(h):
            row_off = y * w
            for x in range(w):
                idx = row_off + x
                if visited[idx] or px[x, y][3] < 24:
                    continue
                comp: list[tuple[int, int]] = []
                q: collections.deque[tuple[int, int]] = collections.deque([(x, y)])
                visited[idx] = 1
                while q:
                    cx, cy = q.popleft()
                    comp.append((cx, cy))
                    for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                        if 0 <= nx < w and 0 <= ny < h:
                            nidx = ny * w + nx
                            if not visited[nidx] and px[nx, ny][3] >= 24:
                                visited[nidx] = 1
                                q.append((nx, ny))
                components.append(comp)
        if components:
            largest = max(len(c) for c in components)
            cutoff = max(16, int(largest * min_island_ratio))
            for comp in components:
                if len(comp) < cutoff:
                    islands_removed += 1
                    pixels_pruned += len(comp)
                    for cx, cy in comp:
                        r, g, b, _ = px[cx, cy]
                        px[cx, cy] = (r, g, b, 0)

    # 2. Gentle 1px alpha contraction + slight feather to shave jagged edge halo
    if erode_px > 0:
        r_ch, g_ch, b_ch, a_ch = rgba.split()
        size = max(3, 2 * int(erode_px) + 1)
        a_eroded = a_ch.filter(ImageFilter.MinFilter(size))
        a_soft = a_eroded.filter(ImageFilter.GaussianBlur(0.6))
        rgba = Image.merge("RGBA", (r_ch, g_ch, b_ch, a_soft))
        px = rgba.load()

    # 3. Edge color decontamination: replace semi-transparent fringe RGB with nearest opaque interior RGB
    decontaminated_pixels = 0
    if decontaminate:
        # Collect opaque seed pixels and pull interior RGB outward across fringe pixels (alpha 1..235)
        orig = rgba.copy().load()
        for y in range(h):
            for x in range(w):
                a = orig[x, y][3]
                if 1 <= a <= 235:
                    best_rgb = None
                    for rad in (1, 2, 3):
                        rs = gs = bs = cnt = 0
                        for dy in range(-rad, rad + 1):
                            ny = y + dy
                            if not (0 <= ny < h):
                                continue
                            for dx in range(-rad, rad + 1):
                                nx = x + dx
                                if 0 <= nx < w and orig[nx, ny][3] >= 240:
                                    cr, cg, cb, _ = orig[nx, ny]
                                    rs += cr
                                    gs += cg
                                    bs += cb
                                    cnt += 1
                        if cnt:
                            best_rgb = (rs // cnt, gs // cnt, bs // cnt)
                            break
                    if best_rgb is not None:
                        px[x, y] = (*best_rgb, a)
                        decontaminated_pixels += 1

    rgba.save(path)
    return {
        "islands_removed": islands_removed,
        "pixels_pruned": pixels_pruned,
        "decontaminated_pixels": decontaminated_pixels,
    }


def save_cutout_qc_sheet(cutout_path: Path, qc_path: Path) -> str:
    """Save a 2-up inspection sheet (dark charcoal + high-contrast magenta) to catch ragged edges early."""
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise RuntimeError("--qc-sheet requires Pillow (PIL)") from exc

    with Image.open(cutout_path) as im:
        fg = im.convert("RGBA")
        fg.thumbnail((520, 620), Image.Resampling.LANCZOS)
    pw, ph = max(320, fg.width + 24), max(320, fg.height + 24)
    sheet = Image.new("RGB", (pw * 2 + 36, ph + 44), (16, 18, 24))
    draw = ImageDraw.Draw(sheet)
    panels = [
        ("DARK CHECK (catches white/light halo)", (24, 27, 34), 12),
        ("MAGENTA CHECK (catches dark/torn debris)", (215, 38, 168), pw + 24),
    ]
    for title, bg_col, x0 in panels:
        draw.text((x0, 8), title, fill=(245, 245, 250))
        draw.rectangle([x0, 28, x0 + pw, 28 + ph], fill=bg_col)
        ox = x0 + (pw - fg.width) // 2
        oy = 28 + (ph - fg.height) // 2
        sheet.paste(fg, (ox, oy), fg)
    qc_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(qc_path, quality=92)
    return str(qc_path)


def build_card_fan_image(
    spec: dict[str, Any],
    *,
    scale_mult: float = 1.0,
) -> Any:
    """Build a razor-sharp transparent RGBA fan of official card renders with layered shadows."""
    try:
        from PIL import Image, ImageFilter
    except ImportError as exc:
        raise RuntimeError("build-card-fan requires Pillow (PIL)") from exc

    width = int(spec.get("width", 1176))
    height = int(spec.get("height", 597))
    cx0, cy0 = spec.get("lens_center", [604, 314])
    cards = spec.get("cards", [])
    if not isinstance(cards, list) or not cards:
        raise ValueError("card fan spec requires a non-empty 'cards' list")

    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    for item in cards:
        card_path = Path(item["path"])
        with Image.open(card_path) as im:
            rgba = im.convert("RGBA")
            bbox = rgba.getbbox()
            if bbox:
                rgba = rgba.crop(bbox)
        target_h = max(16, int(round(float(item["height"]) * scale_mult)))
        target_w = max(12, int(round(rgba.width * (target_h / rgba.height))))
        card = rgba.resize((target_w, target_h), Image.Resampling.LANCZOS)
        rot = card.rotate(float(item.get("angle", 0.0)), resample=Image.Resampling.BICUBIC, expand=True)

        x = int(round(cx0 + (float(item["x"]) - cx0) * scale_mult))
        y = int(round(cy0 + (float(item["y"]) - cy0) * scale_mult))
        shadow_alpha = int(item.get("shadow_alpha", 160))
        if shadow_alpha > 0:
            alpha = rot.split()[3]
            shad = Image.new("RGBA", (rot.width + 24, rot.height + 24), (0, 0, 0, 0))
            shad_a = alpha.point(lambda a: int(a * shadow_alpha / 255))
            shad_solid = Image.new("RGBA", rot.size, (4, 3, 14, 255))
            shad_solid.putalpha(shad_a)
            shad.paste(shad_solid, (12, 16))
            shad = shad.filter(ImageFilter.GaussianBlur(7))
            canvas.alpha_composite(shad, (x - shad.width // 2, y - shad.height // 2))
        canvas.alpha_composite(rot, (x - rot.width // 2, y - rot.height // 2))
    return canvas


def validate_recipe(recipe: dict[str, Any]) -> list[str]:
    """Validate a JSON cover composition recipe before invoking PhotoCraft."""
    errors: list[str] = []
    if not isinstance(recipe, dict):
        return ["recipe root must be a JSON object"]
    template = recipe.get("template")
    new_doc = recipe.get("new")
    if bool(template) == bool(new_doc):
        errors.append("recipe requires exactly one of 'template' (file path) or 'new' (canvas spec)")
    steps = recipe.get("steps")
    if not isinstance(steps, list) or not steps:
        errors.append("recipe requires a non-empty 'steps' array")
    else:
        for idx, step in enumerate(steps):
            if not isinstance(step, dict):
                errors.append(f"steps[{idx}] must be an object")
                continue
            cmd = step.get("cmd")
            params = step.get("params", {})
            if not isinstance(cmd, str) or not cmd.strip():
                errors.append(f"steps[{idx}].cmd must be a non-empty string")
            if not isinstance(params, dict):
                errors.append(f"steps[{idx}].params must be an object")
            elif cmd == "layer.setProps" and ("blendMode" in params or "blend_mode" in params):
                errors.append(
                    f"steps[{idx}].params uses unsupported 'blendMode'/'blend_mode'; "
                    "PhotoCraft layer.setProps requires 'blend' (e.g. 'Screen', 'Multiply')"
                )
    return errors


def build_run_argv(
    cli: Path,
    *,
    input_file: Path | None,
    new_spec: dict[str, Any] | None,
    steps: list[tuple[str, dict[str, Any]]],
    out_path: Path,
    metadata: str | None = None,
    quality: int | None = None,
) -> list[str]:
    """Build exact `photocraft-cli run` argv list."""
    argv = [str(cli), "run"]
    if input_file is not None:
        argv.append(str(input_file))
    elif new_spec is not None:
        argv.extend(["--new", json.dumps(new_spec, ensure_ascii=False)])
    else:
        raise ValueError("either input_file or new_spec is required")
    for cmd_id, params in steps:
        argv.extend(["--cmd", cmd_id, "--params", json.dumps(params, ensure_ascii=False)])
    if metadata is not None:
        argv.extend(["--metadata", metadata])
    if quality is not None:
        argv.extend(["--quality", str(int(quality))])
    argv.extend(["--out", str(out_path)])
    return argv


def _trim_white_letterbox(src: Path, dst: Path, threshold: int = 245) -> tuple[int, int]:
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("--trim-letterbox requires Pillow (PIL)") from exc
    with Image.open(src) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        pix = rgb.load()
        min_x, min_y, max_x, max_y = w, h, -1, -1
        for y in range(h):
            for x in range(w):
                r, g, b = pix[x, y]
                if min(r, g, b) < threshold:
                    if x < min_x:
                        min_x = x
                    if x > max_x:
                        max_x = x
                    if y < min_y:
                        min_y = y
                    if y > max_y:
                        max_y = y
        cropped = im.crop((min_x, min_y, max_x + 1, max_y + 1)) if max_x >= min_x else im
        cropped.save(dst)
        return cropped.size


def _trim_transparent_alpha(path: Path) -> tuple[int, int]:
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("--trim-alpha requires Pillow (PIL)") from exc
    with Image.open(path) as im:
        rgba = im.convert("RGBA")
        bbox = rgba.getbbox()
        if bbox:
            rgba = rgba.crop(bbox)
            rgba.save(path)
        return rgba.size


def _try_rembg_cutout(src: Path, out: Path, *, flip_horizontal: bool = False) -> bool:
    """Use neural rembg segmentation when installed; returns False if unavailable."""
    try:
        from PIL import Image
        from rembg import remove  # type: ignore[import-not-found]
    except ImportError:
        return False
    with Image.open(src) as im:
        result = remove(im.convert("RGBA"))
        if flip_horizontal:
            result = result.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        result.save(out)
    return True


def cmd_find_cli(args: argparse.Namespace) -> int:
    cli = find_photocraft_cli(args.cli)
    if cli is None:
        payload = {
            "found": False,
            "path": None,
            "version": None,
            "hint": "Install PhotoCraft or pass --cli / PHOTOCRAFT_CLI",
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 1
    proc = _run_cli(cli, ["--version"], timeout=15)
    payload = {
        "found": True,
        "path": str(cli),
        "version": proc.stdout.strip() or proc.stderr.strip(),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    cli = find_photocraft_cli(args.cli)
    if cli is None:
        print("error: photocraft-cli not found", file=sys.stderr)
        return 2
    target = Path(args.file)
    if not target.is_file():
        print(f"error: file not found: {target}", file=sys.stderr)
        return 2
    proc = _run_cli(cli, ["info", str(target)], timeout=120)
    if proc.returncode != 0:
        print(proc.stderr or proc.stdout, file=sys.stderr)
        return proc.returncode
    doc = json.loads(proc.stdout.lstrip("\ufeff"))
    rows = summarize_layer_tree(doc.get("layers", []))
    report = {
        "file": str(target),
        "width": doc.get("width"),
        "height": doc.get("height"),
        "mode": doc.get("mode"),
        "depth": doc.get("depth"),
        "resolution": doc.get("resolution"),
        "layer_count": len(rows),
        "warnings": sorted(set(doc.get("warnings") or [])),
        "layers": rows if args.max_depth is None else [r for r in rows if r["depth"] <= args.max_depth],
    }
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"{report['file']} ({report['width']}x{report['height']} {report['mode']} {report['depth']}-bit, {report['layer_count']} layers)")
        for warn in report["warnings"]:
            print(f"  WARN: {warn}")
        for r in report["layers"]:
            indent = "  " * r["depth"]
            vis = "ON " if r["visible"] else "off"
            extras = " ".join(
                t for t, flag in [("MASK", r["has_mask"]), ("CLIP", r["clipped"]), ("FX", r["has_fx"])] if flag
            )
            print(f"{indent}[{r['id']}] {r['name']} <{vis} {r['kind']}{(' ' + extras) if extras else ''}>")
    return 0


def cmd_cutout(args: argparse.Namespace) -> int:
    src = Path(args.input)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    remove_colors = [c.strip() for c in args.remove_colors.split(",") if c.strip()] if args.remove_colors else None
    protect_rect = None
    if args.protect_rect:
        parts = [int(v.strip()) for v in args.protect_rect.split(",")]
        if len(parts) != 4:
            print("error: --protect-rect requires x,y,w,h", file=sys.stderr)
            return 2
        protect_rect = (parts[0], parts[1], parts[2], parts[3])

    engine_used = "photocraft"
    with tempfile.TemporaryDirectory(prefix="psdteam-cutout-") as tmp:
        work_in = src
        if args.trim_letterbox:
            work_in = Path(tmp) / "trimmed.png"
            _trim_white_letterbox(src, work_in)

        if args.engine in ("auto", "rembg") and _try_rembg_cutout(work_in, out, flip_horizontal=args.flip_h):
            engine_used = "rembg"
        elif args.engine == "rembg":
            print("error: --engine rembg requested, but rembg is not installed", file=sys.stderr)
            return 2
        else:
            cli = find_photocraft_cli(args.cli)
            if cli is None:
                print("error: photocraft-cli not found", file=sys.stderr)
                return 2
            steps = build_cutout_steps(
                remove_colors=remove_colors,
                fuzziness=args.fuzziness,
                protect_rect=protect_rect,
                protect_ellipse=not args.protect_box,
                expand_px=args.expand,
                feather_px=args.feather,
                flip_horizontal=args.flip_h,
            )
            argv = build_run_argv(
                cli,
                input_file=work_in,
                new_spec=None,
                steps=steps,
                out_path=out,
                metadata="none",
            )
            proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
            if proc.returncode != 0:
                print(proc.stderr or proc.stdout, file=sys.stderr)
                return proc.returncode

    cleanup_stats = None
    if args.clean_islands or args.decontaminate:
        cleanup_stats = clean_cutout_alpha(
            out,
            min_island_ratio=args.min_island_ratio if args.clean_islands else 0.0,
            erode_px=args.erode if args.decontaminate else 0,
            decontaminate=args.decontaminate,
        )
    final_size = _trim_transparent_alpha(out) if args.trim_alpha else None
    qc_sheet = save_cutout_qc_sheet(out, Path(args.qc_sheet)) if args.qc_sheet else None
    print(
        json.dumps(
            {
                "ok": True,
                "engine": engine_used,
                "input": str(src),
                "output": str(out),
                "bytes": out.stat().st_size,
                "trimmed_size": list(final_size) if final_size else None,
                "cleanup": cleanup_stats,
                "qc_sheet": qc_sheet,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _parse_hex_rgb(hex_color: str) -> tuple[int, int, int]:
    s = hex_color.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        raise ValueError(f"Expected #RRGGBB color, got {hex_color!r}")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def _fbm_ring_radii(
    n_pts: int,
    *,
    rx: float,
    ry: float,
    roughness: float = 0.11,
    seed: int = 42,
) -> list[tuple[float, float]]:
    """Generate deterministic multi-octave jagged paper-tear contour points around (0, 0)."""
    rng = random.Random(seed)
    octaves = [
        (3, 0.34, rng.uniform(0.0, math.tau)),
        (5, 0.24, rng.uniform(0.0, math.tau)),
        (9, 0.18, rng.uniform(0.0, math.tau)),
        (17, 0.12, rng.uniform(0.0, math.tau)),
        (31, 0.08, rng.uniform(0.0, math.tau)),
        (59, 0.04, rng.uniform(0.0, math.tau)),
    ]
    pts: list[tuple[float, float]] = []
    for i in range(n_pts):
        ang = (i / n_pts) * math.tau
        disp = 0.0
        for freq, amp, phase in octaves:
            disp += amp * math.sin(freq * ang + phase)
        # Sharp micro-paper teeth
        tooth = rng.uniform(-0.022, 0.022)
        scale = 1.0 + roughness * disp + tooth
        pts.append((math.cos(ang) * rx * scale, math.sin(ang) * ry * scale))
    return pts


def build_torn_parchment_overlay(
    *,
    width: int = 1176,
    height: int = 597,
    parchment_path: Path | None = None,
    gear_path: Path | None = None,
    center: tuple[float, float] | None = None,
    hole_rx: float = 415.0,
    hole_ry: float = 258.0,
    roughness: float = 0.13,
    lip_px: int = 7,
    claw_rips: bool = False,
    glow_color: str | None = None,
    seed: int = 42,
) -> Any:
    """Build a prime-Manacost ragged torn-parchment RGBA overlay with fibrous white tear lips,
    optional sepia tavern gears, optional glowing claw-slash rips, and cast drop shadow.
    """
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

    cx, cy = center if center is not None else (width / 2.0, height * 0.53)

    # 1. Base antique parchment paper canvas
    if parchment_path and Path(parchment_path).is_file():
        raw = Image.open(parchment_path).convert("RGB")
        # If raw Blizzard AdventureDungeonCrawl_Paper (1024x1024 with dark wooden frame), crop its parchment center
        if raw.size == (1024, 1024):
            corner = raw.getpixel((12, 12))
            mid = raw.getpixel((512, 320))
            if sum(corner) < 160 and sum(mid) > 350:
                raw = raw.crop((78, 62, 944, 620))
        scale = max(width / raw.width, height / raw.height)
        nw, nh = int(round(raw.width * scale)), int(round(raw.height * scale))
        paper = raw.resize((nw, nh), Image.Resampling.LANCZOS)
        x0, y0 = (nw - width) // 2, (nh - height) // 2
        paper = paper.crop((x0, y0, x0 + width, y0 + height))
        paper = ImageEnhance.Color(paper).enhance(1.06)
        paper = ImageEnhance.Contrast(paper).enhance(1.08)
    else:
        # Procedural warm antique sepia parchment fallback (100% offline deterministic!)
        rng = random.Random(seed)
        paper = Image.new("RGB", (width, height), (206, 174, 126))
        d = ImageDraw.Draw(paper)
        for _ in range(180):
            rx = rng.randint(0, width)
            ry = rng.randint(0, height)
            rad = rng.randint(18, 95)
            shade = rng.randint(-16, 12)
            col = (max(0, min(255, 206 + shade)), max(0, min(255, 174 + shade)), max(0, min(255, 126 + shade)))
            d.ellipse([rx - rad, ry - rad, rx + rad, ry + rad], fill=col)
        paper = paper.filter(ImageFilter.GaussianBlur(14))

    paper_rgba = paper.convert("RGBA")

    # Subtle dark aged vignette around the outer parchment perimeter
    vig = Image.new("L", (width, height), 0)
    vd = ImageDraw.Draw(vig)
    vd.ellipse([width * 0.04, height * 0.02, width * 0.96, height * 0.98], fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(55))
    dark_tint = Image.new("RGBA", (width, height), (36, 20, 8, 130))
    from PIL import ImageOps
    dark_tint.putalpha(ImageOps.invert(vig).point(lambda v: int(v * 0.58)))
    paper_rgba.alpha_composite(dark_tint)

    # 2. Optional vintage sepia tavern gears printed onto the parchment margins (prime Manacost signature!)
    if gear_path and Path(gear_path).is_file():
        g_raw = Image.open(gear_path).convert("RGBA")
        # Convert gear luminance/alpha to dark antique sepia silhouette (strips green VFX glow on MechaJaraxxus gears!)
        g_gray = g_raw.convert("L")
        g_alpha_src = g_raw.getchannel("A")
        # Keep metallic gear core (brighter than dark background, avoiding soft green halo)
        r_ch, g_ch, b_ch = g_raw.convert("RGB").split()
        # Gear metal has low green-minus-red compared to neon green glow
        r_b, g_b, b_b = r_ch.tobytes(), g_ch.tobytes(), b_ch.tobytes()
        a_b = g_alpha_src.tobytes()
        mask_bytes = bytearray(len(a_b))
        for idx in range(len(a_b)):
            rr, gg, bb, aa = r_b[idx], g_b[idx], b_b[idx], a_b[idx]
            green_excess = gg - max(rr, bb)
            luma = (rr + gg + bb) // 3
            if aa > 40 and luma > 42 and green_excess < 28:
                mask_bytes[idx] = min(255, aa)
        g_mask = Image.frombytes("L", g_raw.size, bytes(mask_bytes)).filter(ImageFilter.GaussianBlur(0.8))
        g_sepia = Image.new("RGBA", g_raw.size, (88, 54, 24, 255))
        g_sepia.putalpha(g_mask.point(lambda v: int(v * 0.56)))
        placements = [
            (72, 115, 190, 12),
            (132, 468, 148, -24),
            (width - 78, 128, 185, -18),
            (width - 122, 474, 152, 22),
        ]
        for gx, gy, gsize, gang in placements:
            gp = g_sepia.resize((gsize, gsize), Image.Resampling.LANCZOS).rotate(gang, expand=True)
            paper_rgba.alpha_composite(gp, (int(gx - gp.width // 2), int(gy - gp.height // 2)))

    # 3. Carve organic multi-octave torn opening (2x supersampled!)
    s_w, s_h = width * 2, height * 2
    ring_outer = _fbm_ring_radii(240, rx=hole_rx, ry=hole_ry, roughness=roughness, seed=seed)
    ring_inner = _fbm_ring_radii(240, rx=max(10.0, hole_rx - lip_px), ry=max(10.0, hole_ry - lip_px), roughness=roughness * 1.15, seed=seed + 7)

    # hole_mask: 255 = open hole, 0 = parchment stays
    hole_outer = Image.new("L", (s_w, s_h), 0)
    hole_inner = Image.new("L", (s_w, s_h), 0)
    d_out = ImageDraw.Draw(hole_outer)
    d_in = ImageDraw.Draw(hole_inner)
    d_out.polygon([((cx + x) * 2, (cy + y) * 2) for x, y in ring_outer], fill=255)
    d_in.polygon([((cx + x) * 2, (cy + y) * 2) for x, y in ring_inner], fill=255)

    # Optional organic curved jagged claw-slash rips cutting outward into the parchment wings!
    claw_glow_mask = Image.new("L", (s_w, s_h), 0)
    if claw_rips:
        rng_c = random.Random(seed + 101)
        d_cl = ImageDraw.Draw(claw_glow_mask)
        # Asymmetric curved 3-claw arcs on left & right (natural jagged paper tear, never straight ruler triangles!)
        claw_arcs = [
            # Left wing (sweeping down-right into the opening)
            (108, 198, 255, 258, -16, 8.5),
            (78, 274, 240, 322, -12, 10.5),
            (116, 356, 252, 392, -10, 8.0),
            # Right wing (slightly offset vertically for hand-torn asymmetry!)
            (width - 114, 214, width - 252, 270, 14, 8.0),
            (width - 82, 294, width - 238, 338, 12, 10.0),
            (width - 122, 372, width - 256, 404, 10, 7.5),
        ]
        for x0, y0, x1, y1, bend, half_w in claw_arcs:
            steps = 18
            top_edge_o, bot_edge_o = [], []
            top_edge_i, bot_edge_i = [], []
            dx, dy = x1 - x0, y1 - y0
            ln = max(1.0, math.hypot(dx, dy))
            nx, ny = -dy / ln, dx / ln
            for k in range(steps + 1):
                t = k / steps
                arc = math.sin(t * math.pi)
                # Tapered organic tear width (pointed at outer tip t=0, opens seamlessly into main rip at t=1)
                w_out = half_w * (t ** 0.72) * (0.75 + 0.45 * arc)
                w_in = max(0.0, w_out - lip_px * 0.62)
                cx_t = x0 + dx * t + nx * bend * arc
                cy_t = y0 + dy * t + ny * bend * arc
                jit1 = rng_c.uniform(-2.6, 2.6) * (0.3 + 0.7 * arc)
                jit2 = rng_c.uniform(-2.6, 2.6) * (0.3 + 0.7 * arc)
                top_edge_o.append(((cx_t + nx * (w_out + jit1)) * 2, (cy_t + ny * (w_out + jit1)) * 2))
                bot_edge_o.append(((cx_t - nx * (w_out + jit2)) * 2, (cy_t - ny * (w_out + jit2)) * 2))
                top_edge_i.append(((cx_t + nx * (w_in + jit1 * 0.7)) * 2, (cy_t + ny * (w_in + jit1 * 0.7)) * 2))
                bot_edge_i.append(((cx_t - nx * (w_in + jit2 * 0.7)) * 2, (cy_t - ny * (w_in + jit2 * 0.7)) * 2))
            poly_o = top_edge_o + list(reversed(bot_edge_o))
            poly_i = top_edge_i + list(reversed(bot_edge_i))
            d_out.polygon(poly_o, fill=255)
            d_in.polygon(poly_i, fill=255)
            d_cl.polygon(poly_o, fill=255)

    hole_outer_sm = hole_outer.resize((width, height), Image.Resampling.LANCZOS)
    hole_inner_sm = hole_inner.resize((width, height), Image.Resampling.LANCZOS)

    # 4. Build final RGBA canvas:
    #    Layer A: Cast drop shadow falling from the parchment onto the scene inside the tear
    #    Layer B: Optional subtle magic bleed glow along torn edges / claw rips
    #    Layer C: Torn fibrous white paper inner lip (between hole_inner and hole_outer)
    #    Layer D: Main aged parchment surface (outside hole_outer)
    out = Image.new("RGBA", (width, height), (0, 0, 0, 0))

    # Drop shadow cast inward into the open tear cavity
    parchment_solid = ImageOps.invert(hole_inner_sm)
    shadow_alpha = parchment_solid.filter(ImageFilter.GaussianBlur(10))
    # Restrict shadow so it only shows INSIDE the open hole (offset +3,+6 px)
    shadow_shifted = Image.new("L", (width, height), 0)
    shadow_shifted.paste(shadow_alpha, (3, 6))
    # Multiply shadow by hole_inner_sm so shadow falls strictly inside the tear!
    sh_b = shadow_shifted.tobytes()
    hi_b = hole_inner_sm.tobytes()
    sh_masked = Image.frombytes(
        "L", (width, height), bytes((sh_b[i] * hi_b[i] * 185) // (255 * 255) for i in range(len(sh_b)))
    )
    shadow_rgba = Image.new("RGBA", (width, height), (8, 5, 14, 255))
    shadow_rgba.putalpha(sh_masked)
    out.alpha_composite(shadow_rgba)

    # Optional glowing energy rim bleeding along claw rips & tear lip
    if glow_color:
        gr, gg, gb = _parse_hex_rgb(glow_color)
        rim_src = claw_glow_mask.resize((width, height), Image.Resampling.LANCZOS) if claw_rips else hole_outer_sm
        rim_blur = rim_src.filter(ImageFilter.GaussianBlur(8))
        glow_rgba = Image.new("RGBA", (width, height), (gr, gg, gb, 255))
        glow_rgba.putalpha(rim_blur.point(lambda v: int(v * 0.65)))
        out.alpha_composite(glow_rgba)

    # Creamy fibrous white torn-pulp inner edge (visible between hole_inner and hole_outer!)
    ho_b = hole_outer_sm.tobytes()
    lip_alpha = Image.frombytes(
        "L", (width, height), bytes(max(0, ho_b[i] - hi_b[i]) for i in range(len(ho_b)))
    )
    lip_rgba = Image.new("RGBA", (width, height), (244, 232, 206, 255))
    lip_rgba.putalpha(lip_alpha)

    # Main aged parchment surface (strictly outside hole_outer)
    paper_alpha = ImageOps.invert(hole_outer_sm)
    paper_rgba.putalpha(paper_alpha)

    out.alpha_composite(lip_rgba)
    out.alpha_composite(paper_rgba)
    return out


def slice_vfx_cell(
    src_path: Path,
    out_path: Path,
    *,
    cols: int = 3,
    rows: int = 2,
    col: int = 0,
    row: int = 0,
    tint_color: str | None = None,
    luma_to_alpha: bool = False,
) -> dict[str, Any]:
    """Slice ONE single cell from a Blizzard VFX sprite sheet so tiled grids never get stamped raw."""
    from PIL import Image

    if cols < 1 or rows < 1 or not (0 <= col < cols) or not (0 <= row < rows):
        raise ValueError(f"Invalid sprite grid cell ({col},{row}) in {cols}x{rows}")

    im = Image.open(src_path).convert("RGBA")
    cw, ch = im.width // cols, im.height // rows
    cell = im.crop((col * cw, row * ch, (col + 1) * cw, (row + 1) * ch))

    if tint_color or luma_to_alpha:
        rgb = _parse_hex_rgb(tint_color) if tint_color else None
        raw_px = cell.tobytes()
        out_px = bytearray(len(raw_px))
        for i in range(0, len(raw_px), 4):
            r, g, b, a = raw_px[i], raw_px[i + 1], raw_px[i + 2], raw_px[i + 3]
            if luma_to_alpha:
                luma = int(0.299 * r + 0.587 * g + 0.114 * b)
                a = min(255, int(luma * 1.4))
            if rgb is not None:
                core = max(0.0, (a / 255.0 - 0.55) / 0.45)
                r = int(rgb[0] * (1.0 - core) + 255.0 * core)
                g = int(rgb[1] * (1.0 - core) + 255.0 * core)
                b = int(rgb[2] * (1.0 - core) + 255.0 * core)
            out_px[i : i + 4] = bytes((r, g, b, a))
        cell = Image.frombytes("RGBA", cell.size, bytes(out_px))

    bbox = cell.getbbox()
    if bbox:
        cell = cell.crop(bbox)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cell.save(out_path)
    return {"output": str(out_path), "size": [cell.width, cell.height], "grid": [cols, rows], "cell": [col, row]}


def cmd_torn_parchment(args: argparse.Namespace) -> int:
    cx = float(args.center_x) if args.center_x is not None else args.width / 2.0
    cy = float(args.center_y) if args.center_y is not None else args.height * 0.53
    img = build_torn_parchment_overlay(
        width=args.width,
        height=args.height,
        parchment_path=Path(args.parchment) if args.parchment else None,
        gear_path=Path(args.gear) if args.gear else None,
        center=(cx, cy),
        hole_rx=float(args.hole_rx),
        hole_ry=float(args.hole_ry),
        roughness=float(args.roughness),
        lip_px=int(args.lip_px),
        claw_rips=bool(args.claw_rips),
        glow_color=args.glow_color,
        seed=int(args.seed),
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    print(json.dumps({"ok": True, "output": str(out), "size": list(img.size)}, ensure_ascii=False, indent=2))
    return 0


def find_realesrgan_cli(explicit: str | None = None) -> Path | None:
    """Locate portable `realesrgan-ncnn-vulkan` executable for GPU AI art upscaling."""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    env_cli = os.environ.get("MANACOST_REALESRGAN_EXE") or os.environ.get("REALESRGAN_CLI")
    if env_cli:
        candidates.append(Path(env_cli))
    found = shutil.which("realesrgan-ncnn-vulkan") or shutil.which("realesrgan-ncnn-vulkan.exe")
    if found:
        candidates.append(Path(found))
    home = Path.home()
    candidates.extend(
        [
            home / "Documents" / "ManacostTeam" / "tools" / "realesrgan" / "realesrgan-ncnn-vulkan.exe",
            home / "Documents" / "ManacostTeam" / "tools" / "realesrgan" / "realesrgan-ncnn-vulkan",
            Path(r"C:\Program Files\realesrgan-ncnn-vulkan\realesrgan-ncnn-vulkan.exe"),
            Path("/usr/local/bin/realesrgan-ncnn-vulkan"),
        ]
    )
    for cand in candidates:
        if cand and cand.is_file():
            return cand
    return None


PREFERRED_UPSCALE_MODELS = (
    "4x_NMKD-Superscale-SP_178000_G",
    "4x_NMKD-Siax_200k",
    "realesrgan-x4plus",
)


def pick_default_upscale_model(cli: Path | None = None) -> str:
    """Pick the best painterly digital-art NCNN model installed alongside `realesrgan-ncnn-vulkan`."""
    exe = cli or find_realesrgan_cli()
    if exe is not None:
        models_dir = exe.parent / "models"
        if models_dir.is_dir():
            for name in PREFERRED_UPSCALE_MODELS:
                if (models_dir / f"{name}.param").is_file() and (models_dir / f"{name}.bin").is_file():
                    return name
    return "realesrgan-x4plus"


def upscale_image(
    src_path: Path,
    out_path: Path,
    *,
    model: str = "auto",
    scale: int = 4,
    cli: Path | None = None,
    min_side_threshold: int = 0,
) -> dict[str, Any]:
    """Upscale a low-res Hearthstone artwork via GPU `realesrgan-ncnn-vulkan` (or copy if already crisp)."""
    from PIL import Image

    src_path = Path(src_path)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src_path) as im:
        orig_w, orig_h = im.size
    if min_side_threshold > 0 and min(orig_w, orig_h) >= min_side_threshold:
        shutil.copy2(src_path, out_path)
        return {
            "ok": True,
            "upscaled": False,
            "reason": "already_high_res",
            "input_size": [orig_w, orig_h],
            "output_size": [orig_w, orig_h],
            "output": str(out_path),
        }

    exe = cli or find_realesrgan_cli()
    if exe is None:
        raise FileNotFoundError("realesrgan-ncnn-vulkan executable not found")
    resolved_model = pick_default_upscale_model(exe) if model == "auto" else model
    models_dir = exe.parent / "models"
    argv = [
        str(exe),
        "-i",
        str(src_path),
        "-o",
        str(out_path),
        "-n",
        resolved_model,
        "-s",
        str(scale),
        "-f",
        "png",
    ]
    if models_dir.is_dir():
        argv.extend(["-m", str(models_dir)])
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    if proc.returncode != 0 or not out_path.is_file():
        raise RuntimeError(f"realesrgan-ncnn-vulkan failed (rc={proc.returncode}): {proc.stderr or proc.stdout}")
    with Image.open(out_path) as out_im:
        out_w, out_h = out_im.size
    return {
        "ok": True,
        "upscaled": True,
        "engine": str(exe),
        "model": resolved_model,
        "scale": scale,
        "input_size": [orig_w, orig_h],
        "output_size": [out_w, out_h],
        "output": str(out_path),
    }


def cmd_upscale(args: argparse.Namespace) -> int:
    exe = find_realesrgan_cli(args.upscaler_cli)
    if exe is None:
        print("error: realesrgan-ncnn-vulkan not found (set MANACOST_REALESRGAN_EXE or install to tools/realesrgan)", file=sys.stderr)
        return 2
    res = upscale_image(
        Path(args.src),
        Path(args.out),
        model=args.model,
        scale=int(args.scale),
        cli=exe,
        min_side_threshold=int(args.min_side),
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def cmd_slice_vfx(args: argparse.Namespace) -> int:
    res = slice_vfx_cell(
        Path(args.src),
        Path(args.out),
        cols=int(args.cols),
        rows=int(args.rows),
        col=int(args.col),
        row=int(args.row),
        tint_color=args.tint,
        luma_to_alpha=bool(args.luma_alpha),
    )
    print(json.dumps({"ok": True, **res}, ensure_ascii=False, indent=2))
    return 0


def cmd_build_card_fan(args: argparse.Namespace) -> int:
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    out_outer = Path(args.out)
    out_outer.parent.mkdir(parents=True, exist_ok=True)
    outer_img = build_card_fan_image(spec, scale_mult=1.0)
    outer_img.save(out_outer)
    result: dict[str, Any] = {"ok": True, "outer": str(out_outer), "size": list(outer_img.size)}
    if args.out_lens:
        out_lens = Path(args.out_lens)
        out_lens.parent.mkdir(parents=True, exist_ok=True)
        lens_img = build_card_fan_image(spec, scale_mult=float(args.scale_mult))
        lens_img.save(out_lens)
        result["lens"] = str(out_lens)
        result["scale_mult"] = float(args.scale_mult)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def cmd_compose(args: argparse.Namespace) -> int:
    recipe_path = Path(args.recipe)
    recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
    errors = validate_recipe(recipe)
    if errors:
        print(json.dumps({"ok": False, "errors": errors}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2
    if args.dry_run:
        print(json.dumps({"ok": True, "dry_run": True, "step_count": len(recipe["steps"])}, ensure_ascii=False, indent=2))
        return 0

    cli = find_photocraft_cli(args.cli)
    if cli is None:
        print("error: photocraft-cli not found", file=sys.stderr)
        return 2

    out_pcraft = Path(args.out_pcraft)
    out_pcraft.parent.mkdir(parents=True, exist_ok=True)
    steps = [(s["cmd"], s.get("params", {})) for s in recipe["steps"]]
    template = Path(recipe["template"]) if recipe.get("template") else None
    if template is not None and not template.is_file():
        print(f"error: template PSD not found: {template}", file=sys.stderr)
        return 2

    argv = build_run_argv(
        cli,
        input_file=template,
        new_spec=recipe.get("new"),
        steps=steps,
        out_path=out_pcraft,
    )
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    if proc.returncode != 0:
        print(proc.stderr or proc.stdout, file=sys.stderr)
        return proc.returncode

    exports: dict[str, Any] = {"pcraft": str(out_pcraft)}
    if args.out_png:
        png_path = Path(args.out_png)
        png_path.parent.mkdir(parents=True, exist_ok=True)
        r = _run_cli(cli, ["convert", str(out_pcraft), str(png_path), "--metadata", "none"], timeout=180)
        if r.returncode != 0:
            print(r.stderr or r.stdout, file=sys.stderr)
            return r.returncode
        exports["png"] = {"path": str(png_path), "bytes": png_path.stat().st_size}
    if args.out_jpg:
        jpg_path = Path(args.out_jpg)
        jpg_path.parent.mkdir(parents=True, exist_ok=True)
        encoded_444 = False
        if args.out_png and Path(args.out_png).is_file():
            try:
                from PIL import Image

                with Image.open(args.out_png) as src_png:
                    src_png.convert("RGB").save(
                        jpg_path,
                        format="JPEG",
                        quality=int(args.quality),
                        subsampling=0,
                        optimize=True,
                    )
                encoded_444 = True
            except ImportError:
                encoded_444 = False
        if not encoded_444:
            r = _run_cli(
                cli,
                ["convert", str(out_pcraft), str(jpg_path), "--quality", str(args.quality), "--metadata", "none"],
                timeout=180,
            )
            if r.returncode != 0:
                print(r.stderr or r.stdout, file=sys.stderr)
                return r.returncode
        exports["jpg"] = {"path": str(jpg_path), "bytes": jpg_path.stat().st_size, "subsampling": "4:4:4" if encoded_444 else "4:2:0"}
    if args.out_psd:
        psd_path = Path(args.out_psd)
        psd_path.parent.mkdir(parents=True, exist_ok=True)
        r = _run_cli(cli, ["convert", str(out_pcraft), str(psd_path)], timeout=300)
        if r.returncode != 0:
            print(r.stderr or r.stdout, file=sys.stderr)
            return r.returncode
        exports["psd"] = {"path": str(psd_path), "bytes": psd_path.stat().st_size}

    print(
        json.dumps(
            {
                "ok": True,
                "step_count": len(steps),
                "exports": exports,
                "stderr_warnings": [line for line in proc.stderr.splitlines() if line.strip()][:20],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="PSDTeam headless PhotoCraft CLI bridge")
    parser.add_argument("--cli", help="Explicit path to photocraft-cli binary")
    sub = parser.add_subparsers(dest="command", required=True)

    p_find = sub.add_parser("find-cli", help="Locate installed photocraft-cli and print version")
    p_find.set_defaults(func=cmd_find_cli)

    p_info = sub.add_parser("inspect", help="Inspect PSD/PCRAFT dimensions, warnings, and layer tree")
    p_info.add_argument("file", help="Path to .psd or .pcraft file")
    p_info.add_argument("--max-depth", type=int, default=None, help="Limit printed layer nesting depth")
    p_info.add_argument("--json", action="store_true", help="Output JSON instead of text tree")
    p_info.set_defaults(func=cmd_inspect)

    p_cut = sub.add_parser("cutout", help="Cut out character art with optional neural engine & alpha cleanup")
    p_cut.add_argument("input", help="Source character artwork (.png/.jpg)")
    p_cut.add_argument("--out", required=True, help="Output transparent .png path")
    p_cut.add_argument("--engine", choices=["auto", "photocraft", "rembg"], default="auto", help="Cutout engine")
    p_cut.add_argument("--remove-colors", help="Comma-separated #rrggbb background island colors to erase on mask")
    p_cut.add_argument("--fuzziness", type=int, default=75, help="Color Range fuzziness 0..200 (default 75)")
    p_cut.add_argument("--protect-rect", help="Protect x,y,w,h region (e.g. glowing eyes) from colorRange erase")
    p_cut.add_argument("--protect-box", action="store_true", help="Use rectangular instead of elliptical protect mask")
    p_cut.add_argument("--expand", type=int, default=2, help="Expand colorRange mask selection px (default 2)")
    p_cut.add_argument("--feather", type=float, default=1.5, help="Feather colorRange mask selection px (default 1.5)")
    p_cut.add_argument("--flip-h", action="store_true", help="Flip cutout horizontally once (linked mask follows)")
    p_cut.add_argument("--trim-letterbox", action="store_true", help="Trim white sidebars before cutout")
    p_cut.add_argument("--clean-islands", action="store_true", help="Prune detached debris islands from alpha mask")
    p_cut.add_argument("--min-island-ratio", type=float, default=0.015, help="Minimum island ratio to keep (default 0.015)")
    p_cut.add_argument("--decontaminate", action="store_true", help="Contract 1px edge and decontaminate fringe color")
    p_cut.add_argument("--erode", type=int, default=1, help="Edge contraction pixels during decontaminate (default 1)")
    p_cut.add_argument("--trim-alpha", action="store_true", help="Crop empty transparent margin after cutout")
    p_cut.add_argument("--qc-sheet", help="Save 2-up dark+magenta cutout inspection sheet before placing on cover")
    p_cut.set_defaults(func=cmd_cutout)

    p_fan = sub.add_parser("build-card-fan", help="Build transparent RGBA card fan (+ optional lens-magnified copy)")
    p_fan.add_argument("spec", help="JSON spec with width, height, lens_center, cards[{path,x,y,angle,height}]")
    p_fan.add_argument("--out", required=True, help="Output outer card fan RGBA .png")
    p_fan.add_argument("--out-lens", help="Optional optically magnified card fan RGBA .png for magnifying glass lens")
    p_fan.add_argument("--scale-mult", type=float, default=1.04, help="Optical zoom multiplier inside lens (default 1.04)")
    p_fan.set_defaults(func=cmd_build_card_fan)

    p_torn = sub.add_parser("torn-parchment", help="Generate prime-Manacost torn-parchment RGBA overlay with fibrous lips, gears & optional claw rips")
    p_torn.add_argument("--out", required=True, help="Output RGBA PNG path")
    p_torn.add_argument("--parchment", help="Optional Blizzard parchment texture PNG (e.g. AdventureDungeonCrawl_Paper.png)")
    p_torn.add_argument("--gear", help="Optional Blizzard gear texture PNG (e.g. MechaJaraxxus_GearBox_Gear_A.png)")
    p_torn.add_argument("--width", type=int, default=1176)
    p_torn.add_argument("--height", type=int, default=597)
    p_torn.add_argument("--center-x", type=float, default=None)
    p_torn.add_argument("--center-y", type=float, default=None)
    p_torn.add_argument("--hole-rx", type=float, default=415.0)
    p_torn.add_argument("--hole-ry", type=float, default=258.0)
    p_torn.add_argument("--roughness", type=float, default=0.13)
    p_torn.add_argument("--lip-px", type=int, default=7)
    p_torn.add_argument("--claw-rips", action="store_true", help="Carve 3 parallel diagonal claw-slash rips on left & right wings")
    p_torn.add_argument("--glow-color", help="Optional #RRGGBB magic bleed along torn edges / claw rips")
    p_torn.add_argument("--seed", type=int, default=42)
    p_torn.set_defaults(func=cmd_torn_parchment)

    p_vfx = sub.add_parser("slice-vfx", help="Slice a single clean cell from a Blizzard VFX sprite sheet with optional tint/luma-alpha")
    p_vfx.add_argument("src", help="Source VFX sprite sheet PNG")
    p_vfx.add_argument("--out", required=True, help="Output sliced cell PNG")
    p_vfx.add_argument("--cols", type=int, default=3)
    p_vfx.add_argument("--rows", type=int, default=2)
    p_vfx.add_argument("--col", type=int, default=0)
    p_vfx.add_argument("--row", type=int, default=0)
    p_vfx.add_argument("--tint", help="Optional #RRGGBB tint color")
    p_vfx.add_argument("--luma-alpha", action="store_true", help="Convert additive black-background luminance to alpha")
    p_vfx.set_defaults(func=cmd_slice_vfx)

    p_up = sub.add_parser("upscale", help="AI-upscale low-res Hearthstone card art via GPU realesrgan-ncnn-vulkan")
    p_up.add_argument("src", help="Input artwork PNG/JPG")
    p_up.add_argument("--out", required=True, help="Output upscaled PNG path")
    p_up.add_argument("--model", default="auto", help="NCNN upscaler model (default: auto -> prefers 4x_NMKD-Superscale-SP_178000_G)")
    p_up.add_argument("--scale", type=int, default=4, choices=(2, 3, 4), help="Upscale factor (default: 4)")
    p_up.add_argument("--min-side", type=int, default=0, help="Skip upscale when min(w,h) >= this value")
    p_up.add_argument("--upscaler-cli", help="Explicit path to realesrgan-ncnn-vulkan executable")
    p_up.set_defaults(func=cmd_upscale)

    p_comp = sub.add_parser("compose", help="Run a JSON cover recipe on a master PSD via PhotoCraft")
    p_comp.add_argument("recipe", help="Path to JSON recipe file")
    p_comp.add_argument("--out-pcraft", required=True, help="Output .pcraft project path")
    p_comp.add_argument("--out-png", help="Optional web PNG export path (--metadata none)")
    p_comp.add_argument("--out-jpg", help="Optional web JPG export path (--metadata none)")
    p_comp.add_argument("--out-psd", help="Optional layered PSD handoff export path")
    p_comp.add_argument("--quality", type=int, default=92, help="JPEG quality 1..100 (default 92)")
    p_comp.add_argument("--dry-run", action="store_true", help="Validate recipe JSON without running PhotoCraft")
    p_comp.set_defaults(func=cmd_compose)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
