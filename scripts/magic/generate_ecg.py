"""魔導書（magic）テーマの直近61日コントリビューション 星辰の連なり（星座）SVG 生成スクリプト。"""

from __future__ import annotations

import argparse
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from magic_theme import (  # noqa: E402
    build_common_defs,
    build_manuscript_frame,
    build_seq_glow_spans,
    get_theme,
    write_dual_theme_svgs,
)

USERNAME = "Swingray350"
OUTPUT_FILENAME = "ecg-graph.svg"

# ローカルスナップショット生成用の初期値（現行 neon ecg-graph.svg の直近61日データと一致）
SNAPSHOT_RECENT_DAYS: list[int] = [0] * 54 + [3, 5, 1, 19, 1, 5, 0]

# プレビューテスト用のモックデータ（61日分）
MOCK_RECENT_DAYS: list[int] = (
    [0, 1, 2, 0, 4, 3, 1, 0, 2, 6] * 5 + [1, 3, 8, 4, 2, 0, 5, 11, 3, 7, 2]
)


def fetch_recent_days(username: str, token: str | None) -> list[int]:
    """GitHub GraphQL API から過去61日分の日別コントリビューション数配列を取得する。"""
    if not token:
        raise RuntimeError("GH_TOKEN environment variable is required to fetch GitHub ECG graph.")

    import requests  # ローカルスナップショット実行時の不要依存を避けるため遅延インポートする

    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            weeks {
              contributionDays {
                contributionCount
                date
              }
            }
          }
        }
      }
    }
    """
    headers = {
        "Authorization": f"Bearer {token}",
        "User-Agent": "Swingray350-Profile-Generator",
    }
    response = requests.post(
        "https://api.github.com/graphql",
        json={"query": query, "variables": {"login": username}},
        headers=headers,
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    if "errors" in payload:
        raise RuntimeError(f"GitHub GraphQL API error: {payload['errors']}")

    days: list[int] = []
    for week in payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]:
        for day in week["contributionDays"]:
            days.append(int(day["contributionCount"]))
    return days[-61:] if len(days) >= 61 else ([0] * (61 - len(days)) + days)


def build_ecg_svg(recent_days: list[int], theme_key: str) -> str:
    """活動日を星としてプロットし星座線で結ぶ魔導書風 Astral Chronicle SVG を生成する。"""
    theme = get_theme(theme_key)
    width, height = 800, 200
    days = recent_days[-61:] if len(recent_days) >= 61 else ([0] * (61 - len(recent_days)) + recent_days)

    actual_max = max(days) if days else 0
    if actual_max <= 8:
        max_count = 8
    else:
        max_count = actual_max + 1 if actual_max % 2 != 0 else actual_max

    plot_x0, plot_x1 = 62.0, 750.0
    plot_w = plot_x1 - plot_x0
    plot_y_bottom, plot_y_top = 152.0, 56.0
    plot_h = plot_y_bottom - plot_y_top

    # 始点・終点・活動日（count > 0）に加え、0と活動日の境界日（登録日前日など）を0ノードとして含め、
    # 非活動期間が斜めの直線で横切られるのを防ぐ
    boundary_zeros = {
        i
        for i, c in enumerate(days)
        if c == 0 and ((i + 1 < len(days) and days[i + 1] > 0) or (i - 1 >= 0 and days[i - 1] > 0))
    }
    node_indices = sorted({0, 60} | boundary_zeros | {i for i, c in enumerate(days) if c > 0})
    peak_idx = -1
    peak_val = 0
    for i, c in enumerate(days):
        if c > peak_val:
            peak_val = c
            peak_idx = i

    node_points: list[str] = []
    star_elements: list[str] = []
    peak_star_block = ""

    for i in node_indices:
        c = days[i]
        x = plot_x0 + (i / 60.0) * plot_w
        y = plot_y_bottom if c <= 0 else plot_y_bottom - (float(c) / max_count) * plot_h
        node_points.append(f"{x:.1f},{y:.1f}")

        if c <= 0:
            star_elements.append(
                f'    <circle cx="{x:.1f}" cy="{y:.1f}" r="2.0" fill="var(--ink-dim, {theme.ink_dim})" opacity="0.65"/>'
            )
        elif i == peak_idx and actual_max > 0:
            peak_star_block = (
                f'  <!-- 最高ピーク地点の一等星（二重八芒星＋クリーム発光脈動） -->\n'
                f'  <g transform="translate({x:.1f},{y:.1f})" filter="url(#ink-glow)">\n'
                f'    <polygon points="0,-8 2,-2 8,0 2,2 0,8 -2,2 -8,0 -2,-2" fill="var(--ink-glow, {theme.ink_glow})"/>\n'
                f'    <polygon points="0,-5.5 1.4,-1.4 5.5,0 1.4,1.4 0,5.5 -1.4,1.4 -5.5,0 -1.4,-1.4" transform="rotate(45)" fill="var(--rubric-glow, {theme.rubric_glow})"/>\n'
                f'    <animate attributeName="opacity" values="0.65;1;0.65" keyTimes="0;0.5;1" dur="2.6s" repeatCount="indefinite"/>\n'
                f'  </g>'
            )
        else:
            ratio = c / actual_max if actual_max > 0 else 0.0
            if ratio >= 0.35:
                star_elements.append(
                    f'    <polygon points="0,-5.5 1.5,-1.5 5.5,0 1.5,1.5 0,5.5 -1.5,1.5 -5.5,0 -1.5,-1.5" '
                    f'transform="translate({x:.1f},{y:.1f})" fill="var(--rubric, {theme.rubric})"/>'
                )
            else:
                star_elements.append(
                    f'    <polygon points="0,-4.0 1.1,-1.1 4.0,0 1.1,1.1 0,4.0 -1.1,1.1 -4.0,0 -1.1,-1.1" '
                    f'transform="translate({x:.1f},{y:.1f})" fill="{theme.pigments[1]}"/>'
                )

    constellation_d = "M " + " L ".join(node_points)

    # 背景の微細な星屑（10日おきの淡い装飾ドット）
    dust_dots: list[str] = []
    for k, d_idx in enumerate(range(5, 58, 9)):
        dx = plot_x0 + (d_idx / 60.0) * plot_w
        dy = plot_y_top + 12.0 + ((k * 37) % 68)
        dust_dots.append(f'    <circle cx="{dx:.1f}" cy="{dy:.1f}" r="1.1"/>')

    # 下部時間軸（15日刻み）
    x_ticks: list[str] = []
    for i in (0, 15, 30, 45, 60):
        xx = plot_x0 + (i / 60.0) * plot_w
        label = "Today" if i == 60 else f"-{60 - i}d"
        color = f"var(--rubric, {theme.rubric})" if i == 60 else f"var(--ink-dim, {theme.ink_dim})"
        weight = ' font-weight="bold"' if i == 60 else ""
        x_ticks.append(
            f'  <line x1="{xx:.1f}" y1="{plot_y_bottom:.1f}" x2="{xx:.1f}" y2="{plot_y_bottom + 4.0:.1f}" '
            f'stroke="var(--ink-dim, {theme.ink_dim})" stroke-width="0.8" stroke-opacity="0.6"/>\n'
            f'  <text x="{xx:.1f}" y="{plot_y_bottom + 17.5:.1f}" class="font-scribe-num" font-size="11"{weight} '
            f'fill="{color}" text-anchor="middle">{label}</text>'
        )

    common_defs = build_common_defs(theme_key)
    frame_defs, frame_body = build_manuscript_frame(width, height, theme, "ecg")
    title_spans = build_seq_glow_spans("Daily Contributions", dur=9.2, begin=0.5)

    dust_block = "\n".join(dust_dots)
    stars_block = "\n".join(star_elements)
    x_ticks_block = "\n".join(x_ticks)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <defs>
{common_defs}
{frame_defs}
  </defs>

{frame_body}

  <!-- カード見出し（順次発光） -->
  <text x="60" y="34" class="font-scribe-head" font-size="22" font-weight="bold" fill="var(--ink, {theme.ink})" letter-spacing="0.8">{title_spans["base"]}</text>
  <text x="60" y="34" class="font-scribe-head" font-size="22" font-weight="bold" fill="var(--ink-glow, {theme.ink_glow})" letter-spacing="0.8" filter="url(#ink-glow)">{title_spans["glow"]}</text>
  <text x="750" y="32" text-anchor="end" class="font-scribe-body" font-size="14" font-style="italic" fill="var(--ink-dim, {theme.ink_dim})">Last 60 Days</text>

  <!-- 背景の天球経緯弧線と星屑ドット -->
  <path d="M 62,136 Q 406,64 750,126" fill="none" stroke="var(--ink-dim, {theme.ink_dim})" stroke-width="0.6" stroke-dasharray="3,4" stroke-opacity="0.32"/>
  <path d="M 62,82 Q 406,148 750,74" fill="none" stroke="var(--ink-dim, {theme.ink_dim})" stroke-width="0.6" stroke-dasharray="3,4" stroke-opacity="0.26"/>
  <g fill="var(--ink-dim, {theme.ink_dim})" opacity="0.28">
{dust_block}
  </g>

  <!-- 基準地平線と補助Y目盛り -->
  <line x1="62" y1="{plot_y_bottom:.1f}" x2="750" y2="{plot_y_bottom:.1f}" stroke="var(--ink-dim, {theme.ink_dim})" stroke-width="0.8" stroke-opacity="0.55"/>
  <text x="53" y="{plot_y_top + 4:.1f}" class="font-scribe-num" font-size="10.5" fill="var(--ink-dim, {theme.ink_dim})" text-anchor="end" opacity="0.75">{max_count}</text>
  <text x="53" y="{plot_y_bottom + 3:.1f}" class="font-scribe-num" font-size="10.5" fill="var(--ink-dim, {theme.ink_dim})" text-anchor="end" opacity="0.75">0</text>
{x_ticks_block}

  <!-- 星座の軌跡線（ベース薄金線＋左から右へ光りながら結ばれるクリーム発光線） -->
  <path d="{constellation_d}" fill="none" stroke="{theme.pigments[1]}" stroke-width="1.2" stroke-opacity="0.38"/>
  <path d="{constellation_d}" fill="none" stroke="var(--ink-glow, {theme.ink_glow})" stroke-width="1.6" stroke-linecap="round" pathLength="100" stroke-dasharray="100 120" stroke-dashoffset="101" filter="url(#ink-glow)">
    <animate attributeName="stroke-dashoffset" values="101;0;0" keyTimes="0;0.58;1" dur="5.2s" repeatCount="indefinite"/>
    <animate attributeName="opacity" values="0.95;0.95;0;0" keyTimes="0;0.75;0.92;1" dur="5.2s" repeatCount="indefinite"/>
  </path>

  <!-- 各活動日の星ノード -->
  <g>
{stars_block}
  </g>

{peak_star_block}
</svg>
"""


def main() -> None:
    """直近61日のコントリビューションを取得（またはスナップショット／モック使用）して魔導書星座SVGを生成する。"""
    parser = argparse.ArgumentParser(description="Generate grimoire Astral Chronicle SVG (dark & light).")
    parser.add_argument("--mock", action="store_true", help="Use mock contribution curve for local preview.")
    parser.add_argument("--snapshot", action="store_true", help="Use bundled current snapshot data without API call.")
    args = parser.parse_args()

    if args.mock:
        recent_days = list(MOCK_RECENT_DAYS)
    elif args.snapshot:
        recent_days = list(SNAPSHOT_RECENT_DAYS)
    else:
        token = os.environ.get("GH_TOKEN")
        recent_days = fetch_recent_days(USERNAME, token)

    written = write_dual_theme_svgs(
        OUTPUT_FILENAME,
        lambda tk: build_ecg_svg(recent_days, tk),
    )
    for p in written:
        print(f"Generated: {p}")


if __name__ == "__main__":
    main()
