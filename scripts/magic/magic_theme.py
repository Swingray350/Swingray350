"""魔導書（magic）テーマ向けのSVG共通装飾・配色・アニメーション生成ユーティリティ。"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from xml.sax.saxutils import escape

# リポジトリルートと magic アセットの出力先ディレクトリ
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
MAGIC_ASSETS_DIR = REPO_ROOT / "assets" / "magic"


@dataclass(frozen=True)
class ThemePalette:
    """魔導書SVGのテーマ別カラーパレットと2段オーラブラー定義。"""

    key: str
    ink: str
    ink_dim: str
    rubric: str
    ink_glow: str
    rubric_glow: str
    pigments: tuple[str, ...]
    matrix_values: str
    outer_std: float
    outer_slope: float
    inner_std: float
    inner_slope: float
    has_light_media: bool


THEMES: dict[str, ThemePalette] = {
    "dark": ThemePalette(
        key="dark",
        ink="#a89c86",
        ink_dim="#7c7160",
        rubric="#ad4343",
        ink_glow="#fff5d6",
        rubric_glow="#ff7070",
        pigments=("#ad4343", "#c9a86a", "#6e8ca8", "#6d967c", "#9576a1", "#a87956"),
        matrix_values="0.82 0 0 0 0  0 0.50 0 0 0  0 0 0.10 0 0  0 0 0 1 0",
        outer_std=4.8,
        outer_slope=0.95,
        inner_std=1.5,
        inner_slope=1.35,
        has_light_media=True,
    ),
    "light": ThemePalette(
        key="light",
        ink="#3a2d21",
        ink_dim="#6b5b49",
        rubric="#8c2626",
        ink_glow="#ffebb0",
        rubric_glow="#ff6b6b",
        pigments=("#8c2626", "#9a7428", "#355675", "#35634b", "#644473", "#7d4f2a"),
        matrix_values="0.80 0 0 0 0  0 0.46 0 0 0  0 0 0.08 0 0  0 0 0 1 0",
        outer_std=4.8,
        outer_slope=1.05,
        inner_std=1.6,
        inner_slope=1.45,
        has_light_media=False,
    ),
}


def get_theme(theme_key: str) -> ThemePalette:
    """指定されたテーマキーに対応するパレットを返す。"""
    if theme_key not in THEMES:
        raise ValueError(f"Unknown magic theme key: {theme_key!r}")
    return THEMES[theme_key]


def build_common_defs(theme_key: str) -> str:
    """既存 magic アセットと統一した CSS 変数・手書きフォント・2段オーラブラーの <defs> 断片を返す。"""
    t = get_theme(theme_key)
    light_media_block = ""
    if t.has_light_media:
        light_media_block = """
      @media (prefers-color-scheme: light) {
        svg {
          --ink-glow: #ffebb0;
          --rubric-glow: #e64545;
        }
      }"""

    return f"""    <style>
      /* 通常時は落ち着いた古書インク色、発光時だけクリーム芯＋琥珀金オーラで明暗差を際立たせる */
      svg {{
        --ink: {t.ink};
        --ink-dim: {t.ink_dim};
        --rubric: {t.rubric};
        --ink-glow: {t.ink_glow};
        --rubric-glow: {t.rubric_glow};
      }}{light_media_block}
      .font-scribe-head {{
        font-family: 'Blackadder ITC', 'Apple Chancery', 'Gabriola', 'Segoe Script', 'Bradley Hand', cursive;
      }}
      .font-scribe-body {{
        font-family: 'Gabriola', 'Apple Chancery', 'Segoe Script', 'Lucida Calligraphy', 'Bradley Hand', cursive;
      }}
      .font-scribe-num {{
        font-family: 'Gabriola', 'Palatino Linotype', 'Book Antiqua', 'Georgia', serif;
      }}
    </style>
    <!-- クリーム・朱色の芯を保ちつつ深みのある琥珀金・朱紅の2段オーラで包み、ライト背景でもくっきり光らせる -->
    <filter id="ink-glow" x="-50%" y="-80%" width="200%" height="260%">
      <feColorMatrix in="SourceGraphic" type="matrix"
        values="{t.matrix_values}" result="auraColor"/>
      <feGaussianBlur in="auraColor" stdDeviation="{t.outer_std}" result="blurOuterRaw"/>
      <feComponentTransfer in="blurOuterRaw" result="auraOuter">
        <feFuncA type="linear" slope="{t.outer_slope}"/>
      </feComponentTransfer>
      <feGaussianBlur in="auraColor" stdDeviation="{t.inner_std}" result="blurInnerRaw"/>
      <feComponentTransfer in="blurInnerRaw" result="auraInner">
        <feFuncA type="linear" slope="{t.inner_slope}"/>
      </feComponentTransfer>
      <feMerge>
        <feMergeNode in="auraOuter"/>
        <feMergeNode in="auraInner"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>"""


def build_seq_glow_spans(
    text: str,
    dur: float,
    begin: float,
    start_sec: float = 0.30,
    char_step_sec: float = 0.08,
    ramp_sec: float = 0.42,
    hold_sec: float = 1.25,
    fade_sec: float = 0.65,
) -> dict[str, str]:
    """文字単位で波状に立ち上がり最後に同時消灯する tspan 列（base / glow）を生成する。

    <text> 要素内に改行・空白が入ると文字間が崩れるため、必ず1行連結で生成する。
    """
    non_space_count = sum(1 for ch in text if ch != " ")
    if non_space_count <= 0:
        raise ValueError(f"Text must contain at least one non-space character: {text!r}")

    all_on_sec = start_sec + (non_space_count - 1) * char_step_sec + ramp_sec
    hold_end_sec = all_on_sec + hold_sec
    fade_end_sec = hold_end_sec + fade_sec

    start_ratio = start_sec / dur
    step = char_step_sec / dur
    ramp = ramp_sec / dur
    hold_end_ratio = hold_end_sec / dur
    fade_end_ratio = fade_end_sec / dur

    s_hold = f"{hold_end_ratio:.4f}"
    s_fade = f"{fade_end_ratio:.4f}"
    n_hold = float(s_hold)
    n_fade = float(s_fade)

    base_parts: list[str] = []
    glow_parts: list[str] = []
    idx = 0
    for ch in text:
        esc = escape(ch)
        if ch == " ":
            base_parts.append(" ")
            glow_parts.append(" ")
            continue
        t_pre = start_ratio + idx * step
        t_on = t_pre + ramp
        s_pre = f"{t_pre:.4f}"
        s_on = f"{t_on:.4f}"
        n_pre = float(s_pre)
        n_on = float(s_on)
        if not (0.0 < n_pre < n_on < n_hold < n_fade < 1.0):
            raise ValueError(
                f"Invalid keyTimes for {text!r} char {idx}: 0;{s_pre};{s_on};{s_hold};{s_fade};1"
            )
        base_parts.append(f"<tspan>{esc}</tspan>")
        glow_parts.append(
            f'<tspan fill-opacity="0">'
            f'<animate attributeName="fill-opacity" values="0;0;1;1;0;0" '
            f'keyTimes="0;{s_pre};{s_on};{s_hold};{s_fade};1" '
            f'dur="{dur:.1f}s" begin="{begin:.1f}s" repeatCount="indefinite"/>'
            f"{esc}</tspan>"
        )
        idx += 1

    return {
        "base": "".join(base_parts),
        "glow": "".join(glow_parts),
        "hold_end_str": s_hold,
        "fade_end_str": s_fade,
    }


def build_corner_cross(
    cx: float,
    cy: float,
    size: float = 4.5,
    stroke_attr: str = "var(--rubric, #ad4343)",
    dot_r: float = 1.0,
) -> str:
    """古写本風の4端点ドット付きクロス印章SVGグループを返す。"""
    return (
        f'<g transform="translate({cx:.1f}, {cy:.1f})" stroke="{stroke_attr}" stroke-width="0.9" fill="none">'
        f'<line x1="{-size:.1f}" y1="0" x2="{size:.1f}" y2="0"/>'
        f'<line x1="0" y1="{-size:.1f}" x2="0" y2="{size:.1f}"/>'
        f'<circle cx="{-size:.1f}" cy="0" r="{dot_r:.1f}" fill="{stroke_attr}" stroke="none"/>'
        f'<circle cx="{size:.1f}" cy="0" r="{dot_r:.1f}" fill="{stroke_attr}" stroke="none"/>'
        f'<circle cx="0" cy="{-size:.1f}" r="{dot_r:.1f}" fill="{stroke_attr}" stroke="none"/>'
        f'<circle cx="0" cy="{size:.1f}" r="{dot_r:.1f}" fill="{stroke_attr}" stroke="none"/>'
        f"</g>"
    )


def build_manuscript_frame(
    width: int,
    height: int,
    theme: ThemePalette,
    uid: str,
) -> tuple[str, str]:
    """完全透過の写本フレーム（上下フェード二重罫線・縦余白線・四隅クロス印章）のdefsと本体を返す。"""
    defs_str = f"""    <linearGradient id="{uid}-rule-ink" gradientUnits="userSpaceOnUse" x1="16" y1="0" x2="{width - 16}" y2="0">
      <stop offset="0%" stop-color="{theme.ink}" stop-opacity="0"/>
      <stop offset="12%" stop-color="{theme.ink}" stop-opacity="0.72"/>
      <stop offset="88%" stop-color="{theme.ink}" stop-opacity="0.72"/>
      <stop offset="100%" stop-color="{theme.ink}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="{uid}-rule-rubric" gradientUnits="userSpaceOnUse" x1="24" y1="0" x2="{width - 24}" y2="0">
      <stop offset="0%" stop-color="{theme.rubric}" stop-opacity="0"/>
      <stop offset="15%" stop-color="{theme.rubric}" stop-opacity="0.62"/>
      <stop offset="85%" stop-color="{theme.rubric}" stop-opacity="0.62"/>
      <stop offset="100%" stop-color="{theme.rubric}" stop-opacity="0"/>
    </linearGradient>"""

    rubric_stroke = f"var(--rubric, {theme.rubric})"
    cross_tl = build_corner_cross(11.0, 10.5, 4.0, stroke_attr=rubric_stroke)
    cross_tr = build_corner_cross(float(width - 11), 10.5, 4.0, stroke_attr=rubric_stroke)
    cross_bl = build_corner_cross(11.0, float(height - 10.5), 4.0, stroke_attr=rubric_stroke)
    cross_br = build_corner_cross(float(width - 11), float(height - 10.5), 4.0, stroke_attr=rubric_stroke)

    body_str = f"""  <!-- 写本の完全透過フレーム（上下二重細罫線・余白縦ガイド・四隅クロス印章） -->
  <line x1="16" y1="8.5" x2="{width - 16}" y2="8.5" stroke="url(#{uid}-rule-ink)" stroke-width="0.9"/>
  <line x1="24" y1="11.5" x2="{width - 24}" y2="11.5" stroke="url(#{uid}-rule-rubric)" stroke-width="0.7"/>
  <line x1="24" y1="{height - 11.5}" x2="{width - 24}" y2="{height - 11.5}" stroke="url(#{uid}-rule-rubric)" stroke-width="0.7"/>
  <line x1="16" y1="{height - 8.5}" x2="{width - 16}" y2="{height - 8.5}" stroke="url(#{uid}-rule-ink)" stroke-width="0.9"/>
  <line x1="7.5" y1="18" x2="7.5" y2="{height - 18}" stroke="var(--ink-dim, {theme.ink_dim})" stroke-width="0.7" stroke-opacity="0.32"/>
  <line x1="{width - 7.5}" y1="18" x2="{width - 7.5}" y2="{height - 18}" stroke="var(--ink-dim, {theme.ink_dim})" stroke-width="0.7" stroke-opacity="0.32"/>
  {cross_tl}
  {cross_tr}
  {cross_bl}
  {cross_br}"""

    return defs_str, body_str


def write_dual_theme_svgs(
    filename: str,
    render_fn: Callable[[str], str],
    include_light: bool = True,
) -> list[Path]:
    """dark 版（および include_light=True 時は light 版）の魔導書SVGを生成・XML検証して保存する。"""
    targets = [
        ("dark", MAGIC_ASSETS_DIR / "dark" / filename),
    ]
    if include_light:
        targets.append(("light", MAGIC_ASSETS_DIR / "light" / filename))
    written: list[Path] = []
    for theme_key, out_path in targets:
        svg_text = render_fn(theme_key)
        # コメントを除いた実際のSVG要素内に <rect> が含まれていないことを検証する
        stripped_text = re.sub(r"<!--[\s\S]*?-->", "", svg_text)
        if re.search(r"<rect\b", stripped_text):
            raise ValueError(f"Generated SVG must remain transparent without <rect>: {out_path}")
        # 出力前にXMLとして妥当か検証し、破損SVGの書き込みを防ぐ
        ET.fromstring(svg_text)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(svg_text, encoding="utf-8", newline="\n")
        written.append(out_path)
    return written
