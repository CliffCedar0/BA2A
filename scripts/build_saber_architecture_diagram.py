#!/usr/bin/env python3
"""Build a publication-style SABER/Battery A2A architecture diagram.

The diagram is intentionally generated from a compact, editable Python script
instead of a manually assembled slide so the labels can be revised and exported
again without redrawing the figure.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from math import atan2, cos, sin
from pathlib import Path
import textwrap

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "artifacts" / "architecture"
PNG_PATH = OUT_DIR / "saber_battery_a2a_architecture.png"
SVG_PATH = OUT_DIR / "saber_battery_a2a_architecture.svg"

WIDTH = 2400
HEIGHT = 3600

FONT_REGULAR = Path("/System/Library/Fonts/Supplemental/Arial.ttf")
FONT_BOLD = Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")
FONT_MONO = Path("/System/Library/Fonts/Menlo.ttc")


def _font(size: int, *, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_MONO if mono and FONT_MONO.exists() else FONT_BOLD if bold else FONT_REGULAR
    return ImageFont.truetype(str(path), size=size)


def _hex(color: str) -> str:
    color = color.strip()
    if color.startswith("#"):
        return color
    return color


def _rgb(color: str) -> tuple[int, int, int]:
    color = _hex(color).lstrip("#")
    return tuple(int(color[i : i + 2], 16) for i in (0, 2, 4))


@dataclass(frozen=True)
class Card:
    title: str
    bullets: tuple[str, ...]
    code: str
    fill: str
    accent: str


@dataclass(frozen=True)
class Stage:
    step: str
    label: str
    y: int
    h: int
    color: str
    fill: str
    title: str
    subtitle: str


class Renderer:
    def __init__(self) -> None:
        self.image = Image.new("RGB", (WIDTH, HEIGHT), _rgb("#fbfbf8"))
        self.draw = ImageDraw.Draw(self.image)
        self.svg: list[str] = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
            f'viewBox="0 0 {WIDTH} {HEIGHT}">',
            "<defs>",
            '<marker id="arrow-pink" markerWidth="18" markerHeight="14" refX="16" refY="7" '
            'orient="auto" markerUnits="strokeWidth">',
            '<path d="M0,0 L18,7 L0,14 Z" fill="#d596ac"/>',
            "</marker>",
            '<filter id="shadow" x="-10%" y="-10%" width="120%" height="120%">',
            '<feDropShadow dx="0" dy="5" stdDeviation="5" flood-color="#000000" flood-opacity="0.10"/>',
            "</filter>",
            "</defs>",
            '<rect x="0" y="0" width="2400" height="3600" fill="#fbfbf8"/>',
        ]

    def finish(self) -> None:
        self.svg.append("</svg>")
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        self.image.save(PNG_PATH)
        SVG_PATH.write_text("\n".join(self.svg), encoding="utf-8")

    def rounded_rect(
        self,
        x: int,
        y: int,
        w: int,
        h: int,
        *,
        fill: str,
        outline: str | None = None,
        width: int = 2,
        radius: int = 22,
        dash: str | None = None,
        shadow: bool = False,
    ) -> None:
        box = [x, y, x + w, y + h]
        self.draw.rounded_rectangle(
            box,
            radius=radius,
            fill=_rgb(fill),
            outline=None if dash else _rgb(outline or fill),
            width=width,
        )
        if dash and outline:
            self._dashed_line((x + radius, y), (x + w - radius, y), outline, width)
            self._dashed_line((x + radius, y + h), (x + w - radius, y + h), outline, width)
            self._dashed_line((x, y + radius), (x, y + h - radius), outline, width)
            self._dashed_line((x + w, y + radius), (x + w, y + h - radius), outline, width)
            self.draw.arc([x, y, x + 2 * radius, y + 2 * radius], 180, 270, fill=_rgb(outline), width=width)
            self.draw.arc([x + w - 2 * radius, y, x + w, y + 2 * radius], 270, 360, fill=_rgb(outline), width=width)
            self.draw.arc([x, y + h - 2 * radius, x + 2 * radius, y + h], 90, 180, fill=_rgb(outline), width=width)
            self.draw.arc([x + w - 2 * radius, y + h - 2 * radius, x + w, y + h], 0, 90, fill=_rgb(outline), width=width)
        attr = [
            f'x="{x}"',
            f'y="{y}"',
            f'width="{w}"',
            f'height="{h}"',
            f'rx="{radius}"',
            f'fill="{fill}"',
        ]
        if outline:
            attr.extend([f'stroke="{outline}"', f'stroke-width="{width}"'])
        else:
            attr.append('stroke="none"')
        if dash:
            attr.append(f'stroke-dasharray="{dash}"')
        if shadow:
            attr.append('filter="url(#shadow)"')
        self.svg.append(f"<rect {' '.join(attr)}/>")

    def rect(self, x: int, y: int, w: int, h: int, *, fill: str, outline: str | None = None, width: int = 1) -> None:
        self.draw.rectangle([x, y, x + w, y + h], fill=_rgb(fill), outline=_rgb(outline) if outline else None, width=width)
        attr = [f'x="{x}"', f'y="{y}"', f'width="{w}"', f'height="{h}"', f'fill="{fill}"']
        if outline:
            attr.extend([f'stroke="{outline}"', f'stroke-width="{width}"'])
        self.svg.append(f"<rect {' '.join(attr)}/>")

    def line(self, p1: tuple[int, int], p2: tuple[int, int], *, fill: str, width: int = 3, dash: str | None = None) -> None:
        if dash:
            self._dashed_line(p1, p2, fill, width)
        else:
            self.draw.line([p1, p2], fill=_rgb(fill), width=width)
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        self.svg.append(
            f'<line x1="{p1[0]}" y1="{p1[1]}" x2="{p2[0]}" y2="{p2[1]}" '
            f'stroke="{fill}" stroke-width="{width}" stroke-linecap="round"{dash_attr}/>'
        )

    def arrow(self, p1: tuple[int, int], p2: tuple[int, int], *, fill: str = "#d596ac", width: int = 10) -> None:
        self.draw.line([p1, p2], fill=_rgb(fill), width=width)
        angle = atan2(p2[1] - p1[1], p2[0] - p1[0])
        head = 28
        spread = 0.55
        pts = [
            p2,
            (
                int(p2[0] - head * cos(angle - spread)),
                int(p2[1] - head * sin(angle - spread)),
            ),
            (
                int(p2[0] - head * cos(angle + spread)),
                int(p2[1] - head * sin(angle + spread)),
            ),
        ]
        self.draw.polygon(pts, fill=_rgb(fill))
        self.svg.append(
            f'<line x1="{p1[0]}" y1="{p1[1]}" x2="{p2[0]}" y2="{p2[1]}" '
            f'stroke="{fill}" stroke-width="{width}" stroke-linecap="round" marker-end="url(#arrow-pink)"/>'
        )

    def text(
        self,
        text: str,
        x: int,
        y: int,
        *,
        size: int,
        fill: str = "#222222",
        bold: bool = False,
        mono: bool = False,
        anchor: str = "la",
    ) -> None:
        font = _font(size, bold=bold, mono=mono)
        self.draw.text((x, y), text, font=font, fill=_rgb(fill), anchor=anchor)
        svg_anchor = {"la": "start", "lm": "start", "mm": "middle", "ma": "middle", "ra": "end", "rm": "end"}.get(anchor, "start")
        baseline = "middle" if anchor.endswith("m") else "alphabetic"
        weight = "700" if bold else "400"
        family = "Menlo, Consolas, monospace" if mono else "Arial, Helvetica, sans-serif"
        self.svg.append(
            f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" '
            f'font-weight="{weight}" fill="{fill}" text-anchor="{svg_anchor}" '
            f'dominant-baseline="{baseline}">{escape(text)}</text>'
        )

    def wrapped_text(
        self,
        text: str,
        x: int,
        y: int,
        max_w: int,
        *,
        size: int,
        fill: str = "#3a3a3a",
        bold: bool = False,
        mono: bool = False,
        line_h: int | None = None,
        anchor: str = "la",
        max_lines: int | None = None,
    ) -> int:
        font = _font(size, bold=bold, mono=mono)
        lines = _wrap_text(self.draw, text, font, max_w)
        if max_lines is not None and len(lines) > max_lines:
            lines = lines[:max_lines]
            if lines:
                lines[-1] = lines[-1].rstrip(".") + "..."
        line_h = line_h or int(size * 1.25)
        for i, line in enumerate(lines):
            self.text(line, x, y + i * line_h, size=size, fill=fill, bold=bold, mono=mono, anchor=anchor)
        return y + len(lines) * line_h

    def _dashed_line(
        self,
        p1: tuple[int, int],
        p2: tuple[int, int],
        fill: str,
        width: int,
        *,
        dash_len: int = 18,
        gap_len: int = 12,
    ) -> None:
        x1, y1 = p1
        x2, y2 = p2
        dx = x2 - x1
        dy = y2 - y1
        length = max((dx * dx + dy * dy) ** 0.5, 1.0)
        ux = dx / length
        uy = dy / length
        dist = 0.0
        while dist < length:
            end = min(dist + dash_len, length)
            self.draw.line(
                [
                    (int(x1 + ux * dist), int(y1 + uy * dist)),
                    (int(x1 + ux * end), int(y1 + uy * end)),
                ],
                fill=_rgb(fill),
                width=width,
            )
            dist += dash_len + gap_len


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    if not text:
        return [""]
    lines: list[str] = []
    for raw in text.split("\n"):
        if not raw:
            lines.append("")
            continue
        words = raw.split(" ")
        line = ""
        for word in words:
            trial = word if not line else f"{line} {word}"
            bbox = draw.textbbox((0, 0), trial, font=font)
            if bbox[2] - bbox[0] <= max_width or not line:
                line = trial
            else:
                lines.append(line)
                line = word
        if line:
            lines.append(line)
    return lines


def draw_stage_frame(r: Renderer, stage: Stage, x: int = 360, w: int = 1900) -> None:
    r.rounded_rect(x, stage.y, w, stage.h, fill=stage.fill, outline="#9b9b9b", width=4, radius=28, dash="24 16")
    r.text(stage.title, x + w // 2, stage.y + 50, size=34, fill="#2b2b2b", bold=True, anchor="mm")
    r.text(stage.subtitle, x + w // 2, stage.y + 89, size=22, fill="#5d6470", anchor="mm")
    r.text(stage.step, 158, stage.y + stage.h // 2 - 22, size=29, fill=stage.color, bold=True, anchor="mm")
    r.text(stage.label, 158, stage.y + stage.h // 2 + 18, size=27, fill=stage.color, bold=True, anchor="mm")


def draw_card(r: Renderer, x: int, y: int, w: int, h: int, card: Card) -> None:
    r.rounded_rect(x, y, w, h, fill=card.fill, outline="#9ea7b3", width=2, radius=20, shadow=False)
    r.rect(x + 18, y + 18, 9, h - 36, fill=card.accent)
    r.text(card.title, x + w // 2, y + 44, size=26, fill="#1f2933", bold=True, anchor="mm")
    yy = y + 83
    for bullet in card.bullets:
        r.text("•", x + 42, yy, size=24, fill=card.accent, bold=True)
        yy = r.wrapped_text(
            bullet,
            x + 68,
            yy,
            w - 100,
            size=21,
            fill="#323b45",
            line_h=27,
            max_lines=3,
        )
        yy += 8
    r.text(card.code, x + w - 22, y + h - 22, size=18, fill="#69717d", mono=True, anchor="ra")


def draw_small_table(r: Renderer, x: int, y: int, w: int, h: int) -> None:
    r.rounded_rect(x, y, w, h, fill="#ffffff", outline="#b9c1cc", width=2, radius=10)
    cols = 4
    rows = 5
    for i in range(1, cols):
        r.line((x + i * w // cols, y), (x + i * w // cols, y + h), fill="#d7dce3", width=2)
    for j in range(1, rows):
        r.line((x, y + j * h // rows), (x + w, y + j * h // rows), fill="#d7dce3", width=2)
    for j in range(rows):
        fill = "#eef4f8" if j == 0 else "#ffffff"
        r.rect(x + 2, y + j * h // rows + 2, w - 4, h // rows - 3, fill=fill)


def draw_mini_plot(r: Renderer, x: int, y: int, w: int, h: int, *, color: str = "#3877b9") -> None:
    r.rounded_rect(x, y, w, h, fill="#ffffff", outline="#b9c1cc", width=2, radius=10)
    r.line((x + 26, y + h - 26), (x + w - 18, y + h - 26), fill="#aab3bf", width=2)
    r.line((x + 26, y + 18), (x + 26, y + h - 26), fill="#aab3bf", width=2)
    pts: list[tuple[int, int]] = []
    for i in range(10):
        px = x + 32 + i * (w - 62) // 9
        py = y + 34 + int((0.35 + 0.22 * ((i * 7) % 5) / 4 + 0.18 * (i / 9)) * (h - 70))
        pts.append((px, py))
    for p1, p2 in zip(pts, pts[1:]):
        r.line(p1, p2, fill=color, width=5)
    for px, py in pts[::2]:
        r.draw.ellipse([px - 5, py - 5, px + 5, py + 5], fill=_rgb(color))
        r.svg.append(f'<circle cx="{px}" cy="{py}" r="5" fill="{color}"/>')


def draw_cylinders(r: Renderer, x: int, y: int) -> None:
    colors = ["#e1f0f1", "#f6e6bf", "#dfe7fa", "#e9f1dc"]
    labels = ["Lu", "Liu", "BatICM", "NASA"]
    for i, (color, label) in enumerate(zip(colors, labels)):
        cx = x + i * 112
        r.rounded_rect(cx, y + 20, 70, 86, fill=color, outline="#aeb7c1", width=2, radius=18)
        r.text(label, cx + 35, y + 126, size=19, fill="#323b45", bold=True, anchor="mm")


def draw_decision_badges(r: Renderer, x: int, y: int) -> None:
    badges = [
        ("high-confidence reuse", "#5d9c65"),
        ("conditional reuse", "#68a6a5"),
        ("further test", "#c7a14c"),
        ("recycle", "#c4775b"),
        ("audit failed", "#8b6f9f"),
    ]
    yy = y
    for label, color in badges:
        r.rounded_rect(x, yy, 310, 34, fill="#ffffff", outline=color, width=3, radius=16)
        r.text(label, x + 155, yy + 18, size=15, fill=color, bold=True, anchor="mm")
        yy += 38


def draw_decision_panel(r: Renderer, x: int, y: int, w: int, h: int) -> None:
    r.rounded_rect(x, y, w, h, fill="#ffffff", outline="#9ea7b3", width=2, radius=20)
    r.rect(x + 18, y + 18, 9, h - 36, fill="#2b83a6")
    r.text("Five-Level Sorting Decision", x + w // 2, y + 44, size=26, fill="#1f2933", bold=True, anchor="mm")
    yy = y + 84
    for bullet in (
        "Safety-first decision card binds SOH evidence, risk, confidence, applicability, and responsibility boundary.",
        "Reuse is gated before the health score is interpreted.",
    ):
        r.text("•", x + 42, yy, size=24, fill="#2b83a6", bold=True)
        yy = r.wrapped_text(bullet, x + 68, yy, 485, size=21, fill="#323b45", line_h=27, max_lines=3)
        yy += 8
    draw_decision_badges(r, x + w - 330, y + 66)
    r.text("reporting.py / audit_agent.py", x + w - 360, y + h - 22, size=18, fill="#69717d", mono=True, anchor="ra")


def render() -> None:
    r = Renderer()

    stages = [
        Stage("Step 1", "Data Intake", 210, 430, "#bf2f2f", "#fffdf9", "Data Sources, Runtime Inputs, and Audit Scope", "raw BMS data + labels + jurisdictional policy context"),
        Stage("Step 2", "Perception", 740, 540, "#d65f24", "#fff8f1", "Triage and Perception Agent", "charging-window admissibility, protocol binding, and feature/SOH extraction"),
        Stage("Step 3", "Computation", 1380, 710, "#588f45", "#f7fbf4", "Computation Agent and Evidence Assembly", "predictor heads, uncertainty, mechanistic attribution, criterion-card evidence"),
        Stage("Step 4", "Audit", 2200, 710, "#2b83a6", "#f2f9fb", "Audit Agent, Policy Constraints, and Decision Governance", "Path A baseline vs Path B constrained, traceable, boundary-aware audit"),
        Stage("Step 5", "Evaluation", 3010, 380, "#267da0", "#f6fbfd", "Formal Experiments and Exported Artifacts", "source benchmark, transfer behavior, robustness, timing, and report build"),
    ]

    # Title and global runtime wrapper.
    r.text("SABER / Battery A2A Retired-Battery Audit Architecture", WIDTH // 2, 82, size=48, fill="#111827", bold=True, anchor="mm")
    r.text(
        "Code-grounded workflow: AuditRequest -> AgentRuntime -> Triage -> Perception -> Computation -> Audit -> Reports",
        WIDTH // 2,
        132,
        size=24,
        fill="#4b5563",
        anchor="mm",
    )

    # Left timeline.
    r.line((250, 215), (250, 3390), fill="#2f3945", width=3)
    for stage in stages:
        r.draw.ellipse([240, stage.y + stage.h // 2 - 8, 260, stage.y + stage.h // 2 + 8], fill=_rgb(stage.color))
        r.svg.append(f'<circle cx="250" cy="{stage.y + stage.h // 2}" r="10" fill="{stage.color}"/>')
        draw_stage_frame(r, stage)

    # Step 1 cards.
    x0 = 410
    gap = 34
    card_w = 584
    y = 335
    h = 225
    data_cards = [
        Card(
            "Battery Data Domains",
            ("Lu source benchmark, Liu vin93, BatICM, and NASA-style external targets.", "Raw vehicle/BMS CSV, labels, OCV table, model checkpoint."),
            "datasets/*",
            "#ffffff",
            "#bf2f2f",
        ),
        Card(
            "Runtime Request",
            ("AuditRequest carries vehicle file, task type, jurisdiction, policy mode, audit mode.", "AgentRuntimeRequest normalizes the execution contract."),
            "pipeline.py / runtime.py",
            "#ffffff",
            "#7b8aa2",
        ),
        Card(
            "Policy / Reference Corpus",
            ("Local policy corpus stores indexed standards, regulations, guidance, and embeddings.", "Used only as support evidence; it does not generate legal conclusions."),
            "policy_retrieval.py",
            "#ffffff",
            "#8f6aa8",
        ),
    ]
    for i, card in enumerate(data_cards):
        draw_card(r, x0 + i * (card_w + gap), y, card_w, h, card)

    # Step 2 cards.
    y = 890
    card_w = 436
    h = 270
    perception_cards = [
        Card(
            "Triage Gate",
            ("Detect candidate charging windows and required fields.", "Route each input as pass, restricted, or block."),
            "triage.py",
            "#ffffff",
            "#d65f24",
        ),
        Card(
            "Skill 1: Cleaning",
            ("Load Liu-style CSV, validate sequence consistency, find charging segments.", "Emit quality flags and failure flags."),
            "perception_skills.py",
            "#ffffff",
            "#d65f24",
        ),
        Card(
            "Skill 2: Protocol Binding",
            ("Attach temperature band, SOC window, power band, and protocol_id.", "Records context rather than overwriting raw features."),
            "perception_skills.py",
            "#ffffff",
            "#d65f24",
        ),
        Card(
            "Skill 3: Feature + SOH",
            ("Extract 2D cell map, 1D capacity/temp sequences, and 15 point features.", "Estimate capacity SOH, energy SOH, and initial uncertainty."),
            "features.py / model.py",
            "#ffffff",
            "#d65f24",
        ),
    ]
    for i, card in enumerate(perception_cards):
        draw_card(r, x0 + i * (card_w + gap), y, card_w, h, card)
    for i in range(3):
        r.arrow((x0 + (i + 1) * card_w + i * gap + 5, y + h // 2), (x0 + (i + 1) * (card_w + gap) - 8, y + h // 2), width=7)

    # Step 3 cards.
    y = 1530
    top_h = 250
    card_w3 = 590
    comp_top = [
        Card(
            "Predictor Heads",
            ("RF, GPR, SVR, JSON-linear, heuristic, CNN/RNN/LSTM/ResNet-compatible heads.", "Ordered FEATURE_KEYS form the model input vector."),
            "model.py",
            "#ffffff",
            "#588f45",
        ),
        Card(
            "Uncertainty + Shift",
            ("Decompose aleatoric and epistemic uncertainty.", "Inflate epistemic uncertainty under MMD/domain-shift signals; CORAL/OT support analysis."),
            "computation_agent.py / generalization.py",
            "#ffffff",
            "#588f45",
        ),
        Card(
            "Mechanistic Evidence",
            ("Energy integration, internal resistance proxy, capacity fade proxy.", "Rank dominant drivers through feature importance/sensitivity attribution."),
            "computation_agent.py",
            "#ffffff",
            "#588f45",
        ),
    ]
    for i, card in enumerate(comp_top):
        draw_card(r, x0 + i * (card_w3 + gap), y, card_w3, top_h, card)
    for i in range(2):
        r.arrow((x0 + (i + 1) * card_w3 + i * gap + 6, y + top_h // 2), (x0 + (i + 1) * (card_w3 + gap) - 8, y + top_h // 2), width=7)

    y2 = y + top_h + 56
    card_w4 = 900
    bottom_cards = [
        Card(
            "SABER Evidence Package",
            ("schema_version=batteryclaw-evidence-v1; includes SOH, interval, risk, metadata, attributions, hashes.", "This is the contract consumed by the audit layer."),
            "evidence.py / computation_agent.py",
            "#ffffff",
            "#3d7a53",
        ),
        Card(
            "Criterion Cards",
            ("C-PROTO, C-DQ, C-CAP-SOH, C-ENR-SOH, C-UNC, C-THERM, C-IMBAL, C-HIST, C-ATTR, C-PROG, C-META.", "Cards bind evidence_refs, mechanistic_prior, judgment, confidence, applicability."),
            "criterion_cards.py",
            "#ffffff",
            "#3d7a53",
        ),
    ]
    for i, card in enumerate(bottom_cards):
        draw_card(r, x0 + i * (card_w4 + gap), y2, card_w4, 260, card)
    r.arrow((x0 + 920, y + top_h + 10), (x0 + 920, y2 - 14), width=8)
    r.arrow((x0 + card_w4 + 6, y2 + 130), (x0 + card_w4 + gap - 8, y2 + 130), width=7)

    # Step 4 cards.
    y = 2360
    card_w5 = 590
    audit_top = [
        Card(
            "Retrieval Support",
            ("Same-vehicle and related evidence context is attached when an index exists.", "Fallback context records disabled or unavailable retrieval."),
            "retrieval.py",
            "#ffffff",
            "#2b83a6",
        ),
        Card(
            "Policy Constraint Skill",
            ("Route policy domains by jurisdiction, retrieve support hits, and flag compliance gaps.", "Authority labels distinguish statute, regulation, guidance, advisory corpus."),
            "policy_retrieval.py",
            "#ffffff",
            "#2b83a6",
        ),
        Card(
            "Safety + Credibility Gates",
            ("Safety intercepts overheat, overcharge, thermal-runaway, overvoltage, overcurrent.", "Audit admissibility and process credibility locate the bottleneck stage."),
            "audit_agent.py / credibility.py",
            "#ffffff",
            "#2b83a6",
        ),
    ]
    for i, card in enumerate(audit_top):
        draw_card(r, x0 + i * (card_w5 + gap), y, card_w5, 230, card)
    for i in range(2):
        r.arrow((x0 + (i + 1) * card_w5 + i * gap + 6, y + 115), (x0 + (i + 1) * (card_w5 + gap) - 8, y + 115), width=7)

    y2 = y + 285
    path_card = Card(
        "Path A / Path B Audit Reports",
        ("Path A: unconstrained LLM baseline over raw benchmark or SABER evidence.", "Path B: deterministic atomic claim trace + constrained report; scoring uses supported claims."),
        "audit_agent.py",
        "#ffffff",
        "#2b83a6",
    )
    draw_card(r, x0, y2, 900, 230, path_card)
    draw_decision_panel(r, x0 + 934, y2, 900, 230)
    r.arrow((x0 + 902, y2 + 115), (x0 + 926, y2 + 115), width=7)

    # Step 5 cards.
    y = 3145
    card_w = 584
    eval_cards = [
        Card(
            "Unified Formal Runner",
            ("Runs source benchmark, vin93 transfer, BatICM transfer, robustness, timing, and report build.", "Can package current_output for paper writing."),
            "scripts/run_unified_experiments.py",
            "#ffffff",
            "#267da0",
        ),
        Card(
            "Evaluation Metrics",
            ("Prediction: RMSE, MAE, MAPE, Max AE. Audit: hallucination, traceability, grounding, governance.", "Credibility: admissibility and conditional process credibility."),
            "results/current_output/*",
            "#ffffff",
            "#267da0",
        ),
        Card(
            "Exported Artifacts",
            (".evidence.json, .audit.md, audit_reports/path_a, audit_reports/path_b.", "Manifest, tables, figures, and reproducible run logs."),
            "results/* / artifacts/*",
            "#ffffff",
            "#267da0",
        ),
    ]
    for i, card in enumerate(eval_cards):
        draw_card(r, x0 + i * (card_w + gap), y, card_w, 200, card)

    # Inter-stage arrows.
    for upper, lower in zip(stages, stages[1:]):
        cx = 1310
        r.arrow((cx, upper.y + upper.h + 12), (cx, lower.y - 18), width=12)

    # Footer.
    r.text(
        "Figure. Overall workflow of the SABER/Battery A2A retired-battery audit framework.",
        WIDTH // 2,
        3525,
        size=28,
        fill="#111827",
        bold=True,
        anchor="mm",
    )
    r.text(
        "The audit layer consumes structured evidence and criterion cards rather than raw timeseries, preserving traceability and decision boundaries.",
        WIDTH // 2,
        3560,
        size=20,
        fill="#4b5563",
        anchor="mm",
    )

    r.finish()


if __name__ == "__main__":
    render()
