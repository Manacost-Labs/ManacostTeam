#!/usr/bin/env python3
"""Headless bridge to PhotoCraft CLI (photocraft-cli) for Manacost PSDTeam."""

from __future__ import annotations

import argparse
import json
import os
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
    cli = find_photocraft_cli(args.cli)
    if cli is None:
        print("error: photocraft-cli not found", file=sys.stderr)
        return 2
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

    steps = build_cutout_steps(
        remove_colors=remove_colors,
        fuzziness=args.fuzziness,
        protect_rect=protect_rect,
        protect_ellipse=not args.protect_box,
        expand_px=args.expand,
        feather_px=args.feather,
        flip_horizontal=args.flip_h,
    )
    with tempfile.TemporaryDirectory(prefix="psdteam-cutout-") as tmp:
        work_in = src
        if args.trim_letterbox:
            work_in = Path(tmp) / "trimmed.png"
            _trim_white_letterbox(src, work_in)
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
    final_size = _trim_transparent_alpha(out) if args.trim_alpha else None
    print(
        json.dumps(
            {
                "ok": True,
                "input": str(src),
                "output": str(out),
                "bytes": out.stat().st_size,
                "trimmed_size": list(final_size) if final_size else None,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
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
        r = _run_cli(
            cli,
            ["convert", str(out_pcraft), str(jpg_path), "--quality", str(args.quality), "--metadata", "none"],
            timeout=180,
        )
        if r.returncode != 0:
            print(r.stderr or r.stdout, file=sys.stderr)
            return r.returncode
        exports["jpg"] = {"path": str(jpg_path), "bytes": jpg_path.stat().st_size}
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

    p_cut = sub.add_parser("cutout", help="Cut out character art using PhotoCraft removeBackground + mask cleanup")
    p_cut.add_argument("input", help="Source character artwork (.png/.jpg)")
    p_cut.add_argument("--out", required=True, help="Output transparent .png path")
    p_cut.add_argument("--remove-colors", help="Comma-separated #rrggbb background island colors to erase on mask")
    p_cut.add_argument("--fuzziness", type=int, default=75, help="Color Range fuzziness 0..200 (default 75)")
    p_cut.add_argument("--protect-rect", help="Protect x,y,w,h region (e.g. glowing eyes) from colorRange erase")
    p_cut.add_argument("--protect-box", action="store_true", help="Use rectangular instead of elliptical protect mask")
    p_cut.add_argument("--expand", type=int, default=2, help="Expand colorRange mask selection px (default 2)")
    p_cut.add_argument("--feather", type=float, default=1.5, help="Feather colorRange mask selection px (default 1.5)")
    p_cut.add_argument("--flip-h", action="store_true", help="Flip cutout horizontally once (linked mask follows)")
    p_cut.add_argument("--trim-letterbox", action="store_true", help="Trim white sidebars before removeBackground")
    p_cut.add_argument("--trim-alpha", action="store_true", help="Crop empty transparent margin after cutout")
    p_cut.set_defaults(func=cmd_cutout)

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
