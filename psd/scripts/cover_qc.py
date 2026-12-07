#!/usr/bin/env python3
"""Deterministic quality gate for Manacost Hearthstone covers (1176x597)."""

from __future__ import annotations

import argparse
import json
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any

CANONICAL_WIDTH = 1176
CANONICAL_HEIGHT = 597
MAX_XMP_BYTES = 128 * 1024
MAX_JPG_BYTES = 800 * 1024
MAX_PNG_BYTES = 3 * 1024 * 1024
NATIVE_HD_MIN_SIDE = 800
_NON_HERO_SLOTS = frozenset({"bg", "parchment", "gear", "gear_inner", "vfx_left", "vfx_right", "vfx_clash", "vfx_shockwave"})
_SCREEN_VFX_KEYWORDS = ("clash_vfx", "embers", "stardust", "motes", "splinters")


def read_image_header(path: Path) -> tuple[str, int, int]:
    """Read format and pixel dimensions from PNG/JPEG headers using stdlib only."""
    data = path.read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return "PNG", w, h
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            if i + 4 > len(data):
                break
            length = struct.unpack(">H", data[i + 2 : i + 4])[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", data[i + 5 : i + 9])
                return "JPEG", w, h
            i += 2 + length
    try:
        from PIL import Image

        with Image.open(path) as im:
            return (im.format or "UNKNOWN"), im.width, im.height
    except Exception as exc:
        raise ValueError(f"Unsupported or unreadable image format: {path}") from exc


def detect_xmp_bloat(path: Path) -> int:
    """Estimate embedded Adobe XMP metadata payload size in bytes (catches forgotten --metadata none)."""
    raw = path.read_bytes()
    start = raw.find(b"<x:xmpmeta")
    if start == -1:
        return 0
    end = raw.find(b"</x:xmpmeta>", start)
    if end == -1:
        return len(raw) - start
    return (end + len(b"</x:xmpmeta>")) - start


def compute_visual_telemetry(path: Path) -> dict[str, float] | None:
    """Compute prime-Manacost color/contrast/clash telemetry (requires Pillow + numpy)."""
    try:
        import numpy as np
        from PIL import Image
        with Image.open(path) as im:
            rgb = im.convert("RGB").resize((240, 122), Image.Resampling.BILINEAR)
            arr = np.asarray(rgb, dtype=np.float32) / 255.0
    except Exception:
        return None
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0.0)
    hi_sat = float((sat > 0.55).mean())

    # Warm-vs-cool left/right clash
    l_warm = float((r[:, :120] - b[:, :120]).mean())
    r_warm = float((r[:, 120:] - b[:, 120:]).mean())
    warm_clash = abs(l_warm - r_warm)

    # Corner vs center vignette index
    center_lum = float(lum[24:98, 48:192].mean())
    corners = np.concatenate([lum[:24, :36].ravel(), lum[:24, -36:].ravel(), lum[-24:, :36].ravel(), lum[-24:, -36:].ravel()])
    vignette = max(0.0, center_lum - float(corners.mean()))

    return {
        "mean_luminance": round(float(lum.mean()), 3),
        "luminance_std": round(float(lum.std()), 3),
        "mean_saturation": round(float(sat.mean()), 3),
        "high_sat_ratio": round(hi_sat, 3),
        "warm_cool_clash": round(warm_clash, 3),
        "vignette_index": round(vignette, 3),
    }


def save_contact_preview(src: Path, dst: Path) -> str:
    """Create a QC sheet showing full 1176x597 cover + actual site feed card (356x181)."""
    from PIL import Image, ImageDraw

    with Image.open(src) as im:
        full = im.convert("RGB")
        card = full.resize((356, 181), Image.Resampling.LANCZOS)
        w = max(full.width, 356) + 32
        h = full.height + 181 + 78
        canvas = Image.new("RGB", (w, h), (18, 20, 26))
        draw = ImageDraw.Draw(canvas)
        draw.text((16, 10), f"FULL ({full.width}x{full.height})", fill=(240, 244, 250))
        canvas.paste(full, (16, 30))
        y_card = full.height + 46
        draw.text((16, y_card), "FEED CARD PREVIEW (356x181)", fill=(250, 204, 21))
        canvas.paste(card, (16, y_card + 20))
        dst.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(dst, quality=92)
    return str(dst)


def inspect_pcraft_layers(pcraft_path: Path, *, cli: Path | None = None) -> tuple[dict[str, Any] | None, list[dict[str, str]]]:
    """Verify visible PhotoCraft layers: catch VFX layers accidentally left in Normal instead of Screen."""
    issues: list[dict[str, str]] = []
    if cli is None:
        script_dir = Path(__file__).resolve().parent
        if str(script_dir) not in sys.path:
            sys.path.insert(0, str(script_dir))
        try:
            import photocraft_bridge

            cli = photocraft_bridge.find_photocraft_cli()
        except Exception:
            cli = None
    if cli is None or not cli.is_file() or not pcraft_path.is_file():
        return None, issues
    proc = subprocess.run(
        [str(cli), "info", str(pcraft_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    if proc.returncode != 0:
        return None, issues
    info = json.loads(proc.stdout)
    visible_tpl: list[dict[str, Any]] = []

    def _walk(layers: list[dict[str, Any]]) -> None:
        for layer in layers:
            if not layer.get("visible"):
                continue
            name = str(layer.get("name", ""))
            blend = str(layer.get("blend") or layer.get("blendMode") or "Normal")
            if name.startswith("Tpl_") or layer.get("id") == 283:
                visible_tpl.append({"id": layer.get("id"), "name": name, "blend": blend, "opacity": layer.get("opacity", 1.0)})
            low = name.lower()
            if any(k in low for k in _SCREEN_VFX_KEYWORDS) and blend.lower() == "normal":
                issues.append(
                    {
                        "severity": "fail",
                        "code": "vfx_normal_blend",
                        "message": f"Layer {name!r} has blend={blend!r} instead of 'Screen' (causes milky wash over art; use 'blend': 'Screen')",
                    }
                )
            children = layer.get("children")
            if isinstance(children, list) and children:
                _walk(children)

    _walk(info.get("layers") or [])
    return {"pcraft": str(pcraft_path), "checked_layers": visible_tpl}, issues


def inspect_spec_sources(spec_path: Path) -> tuple[dict[str, Any] | None, list[dict[str, str]]]:
    """Audit hero slot artwork resolutions from a template JSON spec (flags 512px center slots)."""
    issues: list[dict[str, str]] = []
    if not spec_path.is_file():
        return None, issues
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    slots = spec.get("slots") or {}
    base_dir = spec_path.parent
    native_hd: list[str] = []
    low_res: list[dict[str, Any]] = []
    for key, raw in slots.items():
        if key in _NON_HERO_SLOTS or not raw:
            continue
        p_str = raw["path"] if isinstance(raw, dict) else str(raw)
        p = Path(p_str)
        if not p.is_absolute():
            p = (base_dir / p).resolve()
        if not p.is_file():
            continue
        try:
            _, w, h = read_image_header(p)
        except Exception:
            continue
        if min(w, h) >= NATIVE_HD_MIN_SIDE:
            native_hd.append(f"{key}:{w}x{h}")
        else:
            low_res.append({"slot": key, "file": p.name, "size": [w, h]})
            if key == "center":
                issues.append(
                    {
                        "severity": "warn",
                        "code": "low_res_center_art",
                        "message": f"Center hero slot uses {w}x{h} ({p.name}); prefer native >={NATIVE_HD_MIN_SIDE}px studio full-art",
                    }
                )
    return {
        "spec": str(spec_path),
        "native_hd_count": len(native_hd),
        "low_res_count": len(low_res),
        "native_hd": native_hd,
        "low_res": low_res,
    }, issues


def inspect_cover(
    path: Path,
    *,
    genre: str = "general",
    pcraft_path: Path | None = None,
    spec_path: Path | None = None,
) -> dict[str, Any]:
    """Run deterministic Manacost cover quality checks on an exported cover image."""
    fmt, w, h = read_image_header(path)
    size_bytes = path.stat().st_size
    xmp_bytes = detect_xmp_bloat(path)
    telemetry = compute_visual_telemetry(path)

    issues: list[dict[str, str]] = []
    if (w, h) != (CANONICAL_WIDTH, CANONICAL_HEIGHT):
        issues.append(
            {
                "severity": "fail",
                "code": "non_canonical_size",
                "message": f"Expected {CANONICAL_WIDTH}x{CANONICAL_HEIGHT}, got {w}x{h}",
            }
        )
    if xmp_bytes > MAX_XMP_BYTES:
        issues.append(
            {
                "severity": "fail",
                "code": "xmp_metadata_bloat",
                "message": f"Embedded XMP metadata is {xmp_bytes // 1024} KB; re-export with --metadata none",
            }
        )
    if fmt == "JPEG" and size_bytes > MAX_JPG_BYTES:
        issues.append(
            {
                "severity": "warn",
                "code": "large_jpeg",
                "message": f"JPEG size is {size_bytes // 1024} KB (> {MAX_JPG_BYTES // 1024} KB target)",
            }
        )
    if fmt == "PNG" and size_bytes > MAX_PNG_BYTES:
        issues.append(
            {
                "severity": "warn",
                "code": "large_png",
                "message": f"PNG size is {size_bytes // 1024} KB (> {MAX_PNG_BYTES // 1024} KB target)",
            }
        )
    if telemetry:
        if telemetry["mean_luminance"] < 0.16 and genre != "brawl":
            issues.append(
                {
                    "severity": "warn",
                    "code": "too_dark",
                    "message": f"Mean luminance {telemetry['mean_luminance']} is very dark for feed readability",
                }
            )
        if telemetry["high_sat_ratio"] < 0.25 and genre != "brawl":
            issues.append(
                {
                    "severity": "warn",
                    "code": "flat_palette",
                    "message": f"High-saturation share {telemetry['high_sat_ratio']:.1%} is below prime Manacost baseline (~47-56%)",
                }
            )
        if genre == "deck_guide" and telemetry["warm_cool_clash"] < 0.06:
            issues.append(
                {
                    "severity": "warn",
                    "code": "low_color_clash",
                    "message": f"Left/right color clash {telemetry['warm_cool_clash']} is low for a deck guide collage",
                }
            )

    pcraft_audit = None
    if pcraft_path is not None:
        pcraft_audit, pc_issues = inspect_pcraft_layers(pcraft_path)
        issues.extend(pc_issues)

    source_audit = None
    if spec_path is not None:
        source_audit, src_issues = inspect_spec_sources(spec_path)
        issues.extend(src_issues)

    has_fail = any(i["severity"] == "fail" for i in issues)
    has_warn = any(i["severity"] == "warn" for i in issues)
    status = "FAIL" if has_fail else ("WARN" if has_warn else "PASS")
    result: dict[str, Any] = {
        "status": status,
        "file": str(path),
        "format": fmt,
        "width": w,
        "height": h,
        "bytes": size_bytes,
        "xmp_bytes": xmp_bytes,
        "genre": genre,
        "telemetry": telemetry,
        "issues": issues,
    }
    if pcraft_audit is not None:
        result["pcraft_audit"] = pcraft_audit
    if source_audit is not None:
        result["source_audit"] = source_audit
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic quality check for Manacost covers")
    parser.add_argument("image", help="Path to exported .jpg or .png cover")
    parser.add_argument(
        "--genre",
        default="general",
        choices=["general", "deck_guide", "battlegrounds", "meta_report", "deck_collection", "patch_balance", "brawl"],
        help="Article genre for palette checks",
    )
    parser.add_argument("--pcraft", help="Optional .pcraft master path to verify Screen blend modes on VFX layers")
    parser.add_argument("--spec", help="Optional template JSON spec path to audit native HD vs 512px source slots")
    parser.add_argument("--contact-preview", help="Optional path to save full + 356x181 feed-card QC preview")
    args = parser.parse_args(argv)

    path = Path(args.image)
    if not path.is_file():
        print(f"error: image not found: {path}", file=sys.stderr)
        return 2
    report = inspect_cover(
        path,
        genre=args.genre,
        pcraft_path=Path(args.pcraft) if args.pcraft else None,
        spec_path=Path(args.spec) if args.spec else None,
    )
    if args.contact_preview:
        report["contact_preview"] = save_contact_preview(path, Path(args.contact_preview))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
