"""魔導書（magic）テーマの使用言語 天体軌道図（オーラリー）SVG 生成スクリプト（ダーク／ライト両対応）。"""

from __future__ import annotations

import argparse
import math
import os
import sys
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))

from magic_theme import (  # noqa: E402
    build_common_defs,
    build_manuscript_frame,
    build_seq_glow_spans,
    get_theme,
    write_dual_theme_svgs,
)

USERNAME = "Swingray350"
OUTPUT_FILENAME = "langs-spectrum.svg"
MAX_SLICES = 5

# ローカルスナップショット生成用の初期値（現行 neon 実測データ 85.2% / 13.8% / 1.0% に一致）
SNAPSHOT_LANGS: dict[str, int] = {
    "Python": 852,
    "JavaScript": 138,
    "HTML": 10,
}

# プレビューテスト用のモックデータ
MOCK_LANGS: dict[str, int] = {
    "Python": 5400,
    "C++": 2800,
    "C": 1100,
    "TypeScript": 500,
    "HTML": 200,
}


def fetch_language_stats(username: str, token: str | None) -> dict[str, int]:
    """GitHub API から非フォークリポジトリの言語別バイト数を取得し合算する。"""
    if token:
        return _fetch_via_graphql(username, token)
    return _fetch_via_rest(username)


def _fetch_via_graphql(username: str, token: str) -> dict[str, int]:
    """GH_TOKEN を利用して GraphQL API から言語統計を一括取得する。"""
    import requests  # ローカルスナップショット実行時の不要依存を避けるため遅延インポートする

    query = """
    query($login: String!) {
      user(login: $login) {
        repositories(ownerAffiliations: OWNER, isFork: false, first: 100) {
          nodes {
            languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
              edges {
                size
                node {
                  name
                }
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

    user_data = payload.get("data", {}).get("user")
    if not user_data:
        raise RuntimeError(f"GitHub user not found: {username}")

    totals: dict[str, int] = {}
    for repo in user_data["repositories"]["nodes"]:
        if not repo or not repo.get("languages"):
            continue
        for edge in repo["languages"]["edges"]:
            lang_name = edge["node"]["name"]
            totals[lang_name] = totals.get(lang_name, 0) + int(edge["size"])
    return totals


def _fetch_via_rest(username: str) -> dict[str, int]:
    """トークン未設定時のフォールバックとして公開 REST API から言語統計を取得する。"""
    import requests  # ローカルスナップショット実行時の不要依存を避けるため遅延インポートする

    headers = {"User-Agent": "Swingray350-Profile-Generator"}
    repos_resp = requests.get(
        f"https://api.github.com/users/{username}/repos?per_page=100",
        headers=headers,
        timeout=30,
    )
    repos_resp.raise_for_status()

    totals: dict[str, int] = {}
    for repo in repos_resp.json():
        if repo.get("fork"):
            continue
        lang_url = repo.get("languages_url")
        if not lang_url:
            continue
        lang_resp = requests.get(lang_url, headers=headers, timeout=30)
        lang_resp.raise_for_status()
        for lang_name, size in lang_resp.json().items():
            totals[lang_name] = totals.get(lang_name, 0) + int(size)
    return totals


def aggregate_languages(
    lang_bytes: dict[str, int],
    palette: tuple[str, ...],
) -> list[tuple[str, int, float, str]]:
    """言語バイト数を上位5件+Otherに集約し、(言語名, バイト数, 割合%, 顔料カラー)のリストを返す。"""
    positive = [(name, size) for name, size in lang_bytes.items() if size > 0]
    if not positive:
        return [("Arcana Null", 1, 100.0, palette[0])]

    positive.sort(key=lambda item: item[1], reverse=True)
    total_bytes = sum(size for _, size in positive)

    top_items = positive[:MAX_SLICES]
    other_bytes = sum(size for _, size in positive[MAX_SLICES:])
    if other_bytes > 0:
        top_items.append(("Other", other_bytes))

    result: list[tuple[str, int, float, str]] = []
    for idx, (name, size) in enumerate(top_items):
        pct = (size / total_bytes) * 100.0
        color = palette[idx % len(palette)]
        result.append((name, size, pct, color))
    return result


def _truncate(text: str, max_len: int) -> str:
    """指定文字数を超えるラベルを省略記号付きで短縮する。"""
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "…"


def build_spectrum_svg(lang_bytes: dict[str, int], theme_key: str) -> str:
    """天体軌道図（オーラリー／惑星運行盤）スタイルの使用言語 SVG を生成する。"""
    theme = get_theme(theme_key)
    width, height = 400, 230
    items = aggregate_languages(lang_bytes, theme.pigments)

    common_defs = build_common_defs(theme_key)
    frame_defs, frame_body = build_manuscript_frame(width, height, theme, "langs")
    title_spans = build_seq_glow_spans("Top Languages", dur=9.4, begin=1.0)

    cx, cy = 108, 130
    m = len(items)
    if m == 1:
        radii = [44.0]
    else:
        radii = [30.0 + (36.0 * idx / (m - 1)) for idx in range(m)]

    orbit_rings: list[str] = []
    planet_groups: list[str] = []
    for idx, ((_, _, pct, color), r) in enumerate(zip(items, radii)):
        circ = 2.0 * math.pi * r
        # 各言語の弧長が割合(%)と厳密に一致し合計360°となるよう、最小長クランプを設けずに算出する
        arc_len = circ * (pct / 100.0)
        # 時計回り公転で惑星ドットを先頭（弧の終端）にするため、12時位置から弧角ぶん戻した角度を始点にする
        arc_start_deg = -90.0 - (pct * 3.6)
        is_outer = idx == m - 1
        dash_attr = ' stroke-dasharray="2,3"' if is_outer and pct < 5.0 else ""
        base_op = max(0.24, 0.36 - idx * 0.03)
        orbit_rings.append(
            f'  <circle cx="{cx}" cy="{cy}" r="{r:.1f}" fill="none" stroke="var(--ink-dim, {theme.ink_dim})" '
            f'stroke-width="0.7"{dash_attr} stroke-opacity="{base_op:.2f}"/>'
        )

        start_deg = (idx * 75) % 360
        dur_sec = 18 + idx * 7
        arc_width = max(1.6, 2.6 - idx * 0.25)
        planet_r = max(2.1, 4.2 - idx * 0.45)
        planet_y = cy - r

        if idx == 0:
            planet_dot = (
                f'    <circle cx="{cx}" cy="{planet_y:.1f}" r="{planet_r:.1f}" fill="{color}" filter="url(#ink-glow)"/>\n'
                f'    <circle cx="{cx}" cy="{planet_y:.1f}" r="2.0" fill="var(--ink-glow, {theme.ink_glow})"/>'
            )
        else:
            planet_dot = f'    <circle cx="{cx}" cy="{planet_y:.1f}" r="{planet_r:.1f}" fill="{color}"/>'

        # round端の線幅分はみ出しによる角度膨張を防ぐため butt 端を使用する
        planet_groups.append(
            f'  <g>\n'
            f'    <animateTransform attributeName="transform" type="rotate" from="{start_deg} {cx} {cy}" '
            f'to="{start_deg + 360} {cx} {cy}" dur="{dur_sec}s" repeatCount="indefinite"/>\n'
            f'    <circle cx="{cx}" cy="{cy}" r="{r:.1f}" fill="none" stroke="{color}" stroke-width="{arc_width:.1f}" '
            f'stroke-linecap="butt" stroke-dasharray="{arc_len:.1f} {circ:.1f}" transform="rotate({arc_start_deg:.2f} {cx} {cy})"/>\n'
            f'{planet_dot}\n'
            f'  </g>'
        )

    top_name, _, top_pct, _ = items[0]
    top_label = escape(_truncate(top_name, 9))

    # 右側の写本凡例リスト（四芒星マーク＋手書き言語名＋点線リーダー＋割合）
    start_y = cy - ((m - 1) * 26.0) / 2.0
    legend_elements: list[str] = []
    for idx, (name, _, pct, color) in enumerate(items):
        y = start_y + idx * 26.0
        label = escape(_truncate(name, 11))
        leader_x1 = 216.0 + min(len(label) * 7.8, 92.0)
        leader_x2 = 328.0
        leader_line = ""
        if leader_x2 > leader_x1 + 8.0:
            leader_line = (
                f'  <line x1="{leader_x1:.1f}" y1="{y + 1.0:.1f}" x2="{leader_x2:.1f}" y2="{y + 1.0:.1f}" '
                f'stroke="var(--ink-dim, {theme.ink_dim})" stroke-width="0.8" stroke-dasharray="1.5,3.5" stroke-opacity="0.55"/>\n'
            )
        legend_elements.append(
            f'  <polygon points="0,-4.5 1.3,-1.3 4.5,0 1.3,1.3 0,4.5 -1.3,1.3 -4.5,0 -1.3,-1.3" '
            f'transform="translate(202, {y:.1f})" fill="{color}"/>\n'
            f'  <text x="213" y="{y + 5.0:.1f}" class="font-scribe-body" font-size="17" fill="var(--ink, {theme.ink})">{label}</text>\n'
            f"{leader_line}"
            f'  <text x="378" y="{y + 5.0:.1f}" class="font-scribe-num" font-size="15" font-weight="bold" fill="{color}" text-anchor="end">{pct:.1f}%</text>'
        )

    orbits_block = "\n".join(orbit_rings)
    planets_block = "\n".join(planet_groups)
    legends_block = "\n".join(legend_elements)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <defs>
{common_defs}
{frame_defs}
  </defs>

{frame_body}

  <!-- カード見出し（順次発光） -->
  <text x="22" y="34" class="font-scribe-head" font-size="22" font-weight="bold" fill="var(--ink, {theme.ink})" letter-spacing="0.8">{title_spans["base"]}</text>
  <text x="22" y="34" class="font-scribe-head" font-size="22" font-weight="bold" fill="var(--ink-glow, {theme.ink_glow})" letter-spacing="0.8" filter="url(#ink-glow)">{title_spans["glow"]}</text>
  <text x="378" y="32" text-anchor="end" class="font-scribe-body" font-size="14" font-style="italic" fill="var(--ink-dim, {theme.ink_dim})">Language Share</text>

  <!-- 天球基準十字線と軌道円 -->
  <line x1="{cx}" y1="54" x2="{cx}" y2="206" stroke="var(--ink-dim, {theme.ink_dim})" stroke-width="0.5" stroke-opacity="0.35"/>
  <line x1="32" y1="{cy}" x2="184" y2="{cy}" stroke="var(--ink-dim, {theme.ink_dim})" stroke-width="0.5" stroke-opacity="0.35"/>
{orbits_block}

  <!-- 公転する言語軌道弧と惑星群 -->
{planets_block}

  <!-- 中央太陽コア（最多言語サマリー＋呼吸発光） -->
  <circle cx="{cx}" cy="{cy}" r="15" fill="none" stroke="{theme.pigments[1]}" stroke-width="1.0" stroke-opacity="0.72"/>
  <text x="{cx}" y="{cy + 4}" class="font-scribe-num" font-size="14.5" font-weight="bold" fill="var(--ink, {theme.ink})" text-anchor="middle">{top_pct:.0f}%</text>
  <text x="{cx}" y="{cy + 4}" class="font-scribe-num" font-size="14.5" font-weight="bold" fill="var(--ink-glow, {theme.ink_glow})" text-anchor="middle" filter="url(#ink-glow)" opacity="0">{top_pct:.0f}%<animate attributeName="opacity" values="0;0;1;0;0" keyTimes="0;0.35;0.50;0.65;1" dur="7.6s" begin="1.2s" repeatCount="indefinite"/></text>

  <!-- 右側凡例リスト -->
{legends_block}
</svg>
"""


def main() -> None:
    """使用言語統計を取得（またはスナップショット／モック使用）して魔導書オーラリーSVGを両テーマで生成する。"""
    parser = argparse.ArgumentParser(description="Generate grimoire celestial orrery languages SVG (dark & light).")
    parser.add_argument("--mock", action="store_true", help="Use mock language stats for local preview.")
    parser.add_argument("--snapshot", action="store_true", help="Use bundled current snapshot stats without API call.")
    args = parser.parse_args()

    if args.mock:
        lang_bytes = dict(MOCK_LANGS)
    elif args.snapshot:
        lang_bytes = dict(SNAPSHOT_LANGS)
    else:
        token = os.environ.get("GH_TOKEN")
        lang_bytes = fetch_language_stats(USERNAME, token)

    written = write_dual_theme_svgs(
        OUTPUT_FILENAME,
        lambda tk: build_spectrum_svg(lang_bytes, tk),
    )
    for p in written:
        print(f"Generated: {p}")


if __name__ == "__main__":
    main()
