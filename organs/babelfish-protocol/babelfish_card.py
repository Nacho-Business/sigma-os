#!/usr/bin/env python3
"""babelfish_card.py - optical Pillow card renderer for babelfish.png."""
from __future__ import annotations

import io
import os
from typing import Any


def _load_font(size: int, *, bold: bool = False, mono: bool = False):
    from PIL import ImageFont  # type: ignore

    cands = (
        [
            "C:/Windows/Fonts/consolab.ttf" if bold else "C:/Windows/Fonts/consola.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
            if bold
            else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        ]
        if mono
        else [
            "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
            if bold
            else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    )
    for p in cands:
        if os.path.isfile(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _wrap_text(draw: Any, text: str, font: Any, max_w: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _draw_babelfish_icon(draw: Any, cx: int, cy: int) -> None:
    """Draw a high-contrast golden-amber & cyan geometric Babel Fish emblem."""
    for r, col in ((64, "#38BDF8"), (84, "#0EA5E9"), (104, "#0284C7")):
        draw.arc([cx + 28 - r // 2, cy - r // 2, cx + 92 + r // 2, cy + r // 2], -40, 40, fill=col, width=4)
    draw.polygon([(cx - 108, cy), (cx - 165, cy - 52), (cx - 148, cy), (cx - 165, cy + 52)], fill="#F59E0B", outline="#FEF3C7")
    draw.polygon([(cx - 28, cy - 40), (cx - 5, cy - 76), (cx + 26, cy - 42)], fill="#06B6D4")
    draw.polygon([(cx - 22, cy + 40), (cx + 4, cy + 68), (cx + 24, cy + 40)], fill="#0891B2")
    draw.ellipse([cx - 114, cy - 46, cx + 62, cy + 46], fill="#FBBF24", outline="#FEF3C7", width=3)
    draw.chord([cx - 72, cy - 44, cx + 22, cy + 44], 120, 240, fill="#0EA5E9")
    draw.ellipse([cx + 18, cy - 20, cx + 42, cy + 4], fill="#0B1220", outline="#FEF3C7", width=2)
    draw.ellipse([cx + 27, cy - 14, cx + 35, cy - 6], fill="#38BDF8")


def render_optical_card_png(payload: dict[str, Any]) -> bytes | None:
    """Render 1600x1880 optical Babelfish card PNG, returning None if Pillow is absent."""
    try:
        from PIL import Image, ImageDraw  # type: ignore
    except ImportError:
        return None

    w, h = 1600, 1880
    img = Image.new("RGB", (w, h), "#F8FAFC")
    draw = ImageDraw.Draw(img)

    f_title = _load_font(42, bold=True)
    f_sub = _load_font(22, bold=True)
    f_sec = _load_font(22, bold=True)
    f_body = _load_font(19)
    f_mono = _load_font(18, mono=True)
    f_foot = _load_font(19, bold=True, mono=True)

    draw.rectangle([0, 0, w, 250], fill="#0B1220")
    draw.rectangle([0, 244, w, 250], fill="#F59E0B")
    _draw_babelfish_icon(draw, 220, 125)
    draw.text((400, 56), "SIGMA-OS  //  BABELFISH PROTOCOL v1.0", font=f_title, fill="#F8FAFC")
    draw.text((400, 118), "FIRST QUEST: BRING ONE EXPORT HOME  /  START OFFLINE", font=f_sub, fill="#38BDF8")
    draw.text(
        (400, 162),
        "Sovereign Local-First Governance & Multi-Provider Mesh  |  github.com/Nacho-Business/sigma-os",
        font=f_body,
        fill="#CBD5E1",
    )

    left_sections = [
        ("01. FIRST QUEST AND OPTIONAL CHAT DISCOVERY", False, [
            "Save one export to a folder you control. See the file count, size, and formats locally:",
            "  python organs/babelfish-protocol/local_inventory.py <export-folder>",
            "- Ask before acting: no send, post, pay, publish, deploy, or config change without YES.",
            "- Run the 6-Question Discovery Interview below BEFORE suggesting architecture edits.",
            "- Capability != permission: having tools or shell never implies authorization.",
            "- Honesty tags: label claims VERIFIED, USER-REPORTED, INFERRED, ASSUMPTION, UNKNOWN, DISPUTED.",
        ]),
        ("02. 6-QUESTION DISCOVERY INTERVIEW", False, [
            "1. Topology: Hub-and-spoke chat bots, DAG, or autonomous worker queue?",
            "2. Approvals: Explicit tap-card YES per hop, or scoped code-gated autonomy?",
            "3. Isolation: Single shared OS box (needs chmod 700 / containers) or multi-node?",
            "4. Quotas: 5h / weekly caps, free remote APIs, paid fallback, or local Ollama?",
            "5. Lineup: How many active bots/agents exist and where do profiles live?",
            "6. Boundaries: Which private catalogs, tax/financial folders stay strictly offline?",
        ]),
        ("03. SEVEN CONSTITUTIONAL ARTICLES", False, [
            "1. Consent: Hardware joins only by an explicit act the Owner performs.",
            "2. Proof: No live generation proof, no cluster membership.",
            "3. Retention: Every log/sweep names its own dry-run-first bound.",
            "4. Size: Measure payload and context limits before streaming.",
            "5. Junk-Tier Honesty: Never claim frontier rigor on janitor/unverified tiers.",
            "6. Verifier (Anti-Cow): No organ without a named consumer and passing test.",
            "7. Boundary: The machinery never self-installs the machinery.",
        ]),
        ("04. UCF AUTHORITY & SMALL-FIX FAST PATH", False, [
            "- 9 Distinct Gates: Read -> Draft -> Local -> Branch -> PR -> Merge -> Publish -> Deploy -> Access.",
            "- Small-Fix Lane: <=3 files & <=50 lines (no secrets, routes, or schema edits) skips",
            "  full ceremony: 1 focused Review + verify_seed.py + Owner YES.",
            "- No-Change Valid: Reporting 'no edit needed' is preferred over busywork churn.",
        ]),
    ]

    right_sections = [
        ("05. ALL 15 CODE-ENFORCED ORGANS (organs/)", False, [
            "FOUNDING FLEET (7): consent-gated-join, cost-priced, dispatch-exactly-once,",
            "  fleet-visible, merkle-chained-memory, retention-bounded, thermal-decay-guard.",
            "OPERATIONAL & GOVERNANCE v2026.12 (8):",
            "  - config-sealed/          CRLF/LF SHA-256 register + named updates (--by --note)",
            "  - violation-ratcheted/    Freeze legacy debt; fail loud on any new regression",
            "  - duplicate-service-gate/ Scoped --kill-class + headless IgnoreNew task audit",
            "  - quota-paced/            Deduped 50/80/95% alarms, fail-open cap, TTL quarantine",
            "  - closed-harvest-loop/    op=consume digest, non-inflation probation, locked chain",
            "  - immune-monitored/       Tri-state healthy/paused/unhealthy/degraded monitor",
            "  - aos-bridge/             Canonical profile drift lint + executable release gate",
            "  - babelfish-protocol/     This dual optical + cryptographic PNG carrier",
        ]),
        ("06. DROP-IN COMMANDS FOR AOS / UCF USERS", True, [
            "# Eliminate pinned-rule drift across all bot profiles:",
            "python organs/aos-bridge/profile_drift_lint.py --canonical ... --profiles-dir ...",
            "# Seal profiles/configs against silent edits:",
            "python organs/config-sealed/config_seal.py --dir ... update --by owner --note init",
            "# Block secrets, personal paths, private terms, license bugs before push:",
            "python organs/aos-bridge/public_release_gate.py --root .",
            "# Verify entire repo integrity + tests cold ($0, 0 network):",
            "python verify_seed.py",
        ]),
        ("07. CRYPTOGRAPHIC ANCHOR & EMBEDDED GROW QUINE", False, [
            "This PNG embeds tEXt (`sigma_babelfish_v1`) + compressed zTXt (`sigma_grow_py_v1`,",
            "carrying boot/mag_grow.py) hash-locked to the anchor below. Extract & grow on any box:",
            "  python organs/babelfish-protocol/babelfish.py extract-grow babelfish.png --out mag_grow.py",
            "  python mag_grow.py --probe  |  python mag_grow.py --spec spec.json --apply --doctor",
        ]),
    ]

    def draw_col(x0: int, col_w: int, sections: list[tuple[str, bool, list[str]]]) -> None:
        y = 280
        for heading, is_mono, bullets in sections:
            draw.rounded_rectangle([x0, y, x0 + col_w, y + 40], radius=6, fill="#0F172A")
            draw.text((x0 + 16, y + 8), heading, font=f_sec, fill="#FBBF24")
            y += 52
            font = f_mono if is_mono else f_body
            line_h = 25 if is_mono else 26
            for item in bullets:
                for wrapped in _wrap_text(draw, item, font, col_w - 28):
                    draw.text((x0 + 14, y), wrapped, font=font, fill="#1E293B")
                    y += line_h
                y += 4
            y += 18

    draw_col(44, 738, left_sections)
    draw_col(818, 738, right_sections)

    draw.rectangle([0, h - 86, w, h], fill="#0B1220")
    draw.rectangle([0, h - 86, w, h - 82], fill="#38BDF8")
    grow_short = (payload.get("grow_sha256") or "none")[:12]
    foot = (
        f"MERKLE={payload['merkle_root'][:12]}.. | GROW_SHA={grow_short}.. | FILES={payload['source_files']} | "
        f"VERIFY: python organs/babelfish-protocol/babelfish.py verify babelfish.png"
    )
    draw.text((44, h - 54), foot, font=f_foot, fill="#E2E8F0")

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
