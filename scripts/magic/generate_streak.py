"""魔導書（magic）テーマの連続コントリビューション（Vigilia Solis・日輪の暦）SVG 生成スクリプト。"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timedelta, timezone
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
OUTPUT_FILENAME = "github-streak.svg"
N_SUNS = 12

# ローカルスナップショット生成用の初期値（現行 neon github-streak.svg: Nov 23 - Nov 28, 6 DAYS に一致）
SNAPSHOT_DAYS: list[tuple[str, int]] = [
    ("2026-11-23", 8),
    ("2026-11-24", 1),
    ("2026-11-25", 19),
    ("2026-11-26", 1),
    ("2026-11-27", 1),
    ("2026-11-28", 5),
]


def _post_graphql(query: str, variables: dict[str, str], token: str) -> dict:
    """GitHub GraphQL API へクエリを送信し、HTTPおよびGraphQLエラーを検証して data を返す。"""
    import requests  # ローカルスナップショット実行時の不要依存を避けるため遅延インポートする

    headers = {
        "Authorization": f"Bearer {token}",
        "User-Agent": "Swingray350-Profile-Generator",
    }
    response = requests.post(
        "https://api.github.com/graphql",
        json={"query": query, "variables": variables},
        headers=headers,
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    if "errors" in payload:
        raise RuntimeError(f"GitHub GraphQL API error: {payload['errors']}")
    return payload.get("data", {})


def fetch_contribution_days(username: str, token: str | None) -> list[tuple[str, int]]:
    """アカウント作成年から現在までの日別コントリビューション数を日付昇順で取得する。"""
    if not token:
        raise RuntimeError("GH_TOKEN environment variable is required to fetch GitHub streak.")

    created_query = """
    query($login: String!) {
      user(login: $login) {
        createdAt
      }
    }
    """
    created_data = _post_graphql(created_query, {"login": username}, token)
    user_info = created_data.get("user")
    if not user_info:
        raise RuntimeError(f"GitHub user not found: {username}")

    start_year = int(user_info["createdAt"][:4])
    now_utc = datetime.now(timezone.utc)
    end_year = now_utc.year
    today_str = now_utc.strftime("%Y-%m-%d")

    calendar_query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          contributionCalendar {
            weeks {
              contributionDays {
                date
                contributionCount
              }
            }
          }
        }
      }
    }
    """

    day_map: dict[str, int] = {}
    for year in range(start_year, end_year + 1):
        data = _post_graphql(
            calendar_query,
            {
                "login": username,
                "from": f"{year}-01-01T00:00:00Z",
                "to": f"{year}-12-31T23:59:59Z",
            },
            token,
        )
        weeks = data["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
        for week in weeks:
            for day in week["contributionDays"]:
                date_str = day["date"]
                # 未来日を含めると現在の連続記録判定がずれるため今日までに制限する
                if date_str <= today_str:
                    day_map[date_str] = int(day["contributionCount"])

    return sorted(day_map.items(), key=lambda item: item[0])


def _format_span(start_str: str, end_str: str) -> str:
    """開始日・終了日の文字列を短い英語表記（例: Nov 23 - Nov 28）へ整形する。"""
    if not start_str or not end_str:
        return "-"
    start_dt = datetime.strptime(start_str, "%Y-%m-%d")
    end_dt = datetime.strptime(end_str, "%Y-%m-%d")
    if start_str == end_str:
        return start_dt.strftime("%b %d")
    return f"{start_dt.strftime('%b %d')} - {end_dt.strftime('%b %d')}"


def calculate_streaks(days: list[tuple[str, int]]) -> dict[str, str | int]:
    """日別コントリビューション一覧から Current Streak と Longest Streak および期間を算出する。"""
    if not days:
        return {
            "current": 0,
            "longest": 0,
            "current_span": "No Active Streak",
            "longest_span": "-",
        }

    longest_streak = 0
    longest_start = ""
    longest_end = ""
    run = 0
    run_start = ""
    for date_str, count in days:
        if count > 0:
            if run == 0:
                run_start = date_str
            run += 1
            if run >= longest_streak:
                longest_streak = run
                longest_start = run_start
                longest_end = date_str
        else:
            run = 0

    idx = len(days) - 1
    if days[idx][1] == 0 and idx > 0 and days[idx - 1][1] > 0:
        idx -= 1

    current_streak = 0
    current_end = ""
    current_start = ""
    while idx >= 0 and days[idx][1] > 0:
        if current_streak == 0:
            current_end = days[idx][0]
        current_start = days[idx][0]
        current_streak += 1
        idx -= 1

    return {
        "current": current_streak,
        "longest": longest_streak,
        "current_span": _format_span(current_start, current_end) if current_streak > 0 else "No Active Streak",
        "longest_span": _format_span(longest_start, longest_end) if longest_streak > 0 else "-",
    }


def _unit_days(count: int) -> str:
    """単数・複数に応じた Day / Days ラベルを返す。"""
    return "Day" if count == 1 else "Days"


def build_streak_svg(info: dict[str, str | int], theme_key: str) -> str:
    """時祷書の12連太陽紋章（日輪の暦）を備えた魔導書風 GitHub Streak SVG を生成する。"""
    theme = get_theme(theme_key)
    width, height = 470, 195
    current = max(0, int(info["current"]))
    longest = max(0, int(info["longest"]))
    current_span = str(info["current_span"])
    longest_span = str(info["longest_span"])

    if longest > 0:
        ratio = min(1.0, current / longest)
        pct = min(100.0, (current / longest) * 100.0)
        lit_count = max(1, min(N_SUNS, round(ratio * N_SUNS))) if current > 0 else 0
    else:
        pct = 0.0
        lit_count = 0

    if current > 0 and current >= longest:
        status_color = f"var(--rubric, {theme.rubric})"
        status_glow = f"var(--rubric-glow, {theme.rubric_glow})"
        status_text = "New Record"
    elif current > 0:
        status_color = theme.pigments[1]
        status_glow = f"var(--ink-glow, {theme.ink_glow})"
        status_text = "Vigilia Active"
    else:
        status_color = f"var(--ink-dim, {theme.ink_dim})"
        status_glow = f"var(--ink-glow, {theme.ink_glow})"
        status_text = "Standby"

    # 12連太陽紋章（達成済み分を左→右へ波状に順次クリーム＆琥珀発光→まとめ消灯）
    start_sec = 0.35
    step_sec = 0.08
    ramp_sec = 0.42
    hold_sec = 1.20
    fade_sec = 0.65
    sun_dur = round(
        max(4.6, start_sec + max(lit_count - 1, 0) * step_sec + ramp_sec + hold_sec + fade_sec + 0.8),
        1,
    )
    all_on_sec = start_sec + max(lit_count - 1, 0) * step_sec + ramp_sec
    s_hold = f"{(all_on_sec + hold_sec) / sun_dur:.4f}"
    s_fade = f"{(all_on_sec + hold_sec + fade_sec) / sun_dur:.4f}"

    suns_base: list[str] = []
    suns_glow: list[str] = []
    for i in range(N_SUNS):
        sx = 36 + i * 36
        sy = 88
        if i < lit_count:
            if i < 4:
                col = theme.pigments[1]
            elif i < 8:
                col = theme.pigments[5]
            else:
                col = theme.rubric
            suns_base.append(
                f'    <use xlink:href="#streak-sun-icon" x="{sx}" y="{sy}" fill="{col}" stroke="{col}" stroke-width="1.2"/>'
            )
            t_pre = (start_sec + i * step_sec) / sun_dur
            t_on = t_pre + ramp_sec / sun_dur
            s_pre = f"{t_pre:.4f}"
            s_on = f"{t_on:.4f}"
            suns_glow.append(
                f'    <use xlink:href="#streak-sun-icon" x="{sx}" y="{sy}" opacity="0">'
                f'<animate attributeName="opacity" values="0;0;1;1;0;0" keyTimes="0;{s_pre};{s_on};{s_hold};{s_fade};1" dur="{sun_dur:.1f}s" repeatCount="indefinite"/>'
                f"</use>"
            )
        else:
            suns_base.append(
                f'    <use xlink:href="#streak-sun-icon" x="{sx}" y="{sy}" fill="none" stroke="var(--ink-dim, {theme.ink_dim})" stroke-width="0.9" stroke-opacity="0.45"/>'
            )

    if current > 0 and current >= longest:
        right_value = "New Record!"
        right_color = f"var(--rubric, {theme.rubric})"
        right_glow = (
            f'  <text x="347" y="164" class="font-scribe-head" font-size="19" font-weight="bold" '
            f'fill="var(--rubric-glow, {theme.rubric_glow})" text-anchor="middle" filter="url(#ink-glow)" opacity="0">'
            f'New Record!<animate attributeName="opacity" values="0;0;1;0;0" keyTimes="0;0.35;0.50;0.65;1" dur="7.0s" begin="0.8s" repeatCount="indefinite"/></text>'
        )
    else:
        remain = max(0, longest - current)
        right_value = f"{remain} {_unit_days(remain)} to Record"
        right_color = f"var(--ink, {theme.ink})"
        right_glow = ""

    common_defs = build_common_defs(theme_key)
    frame_defs, frame_body = build_manuscript_frame(width, height, theme, "streak")
    title_spans = build_seq_glow_spans("Vigilia Solis", dur=9.0, begin=0.5)

    star_x = round(444.0 - len(status_text) * 7.2 - 12.0, 1)
    suns_base_block = "\n".join(suns_base)
    suns_glow_block = "\n".join(suns_glow)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <defs>
{common_defs}
{frame_defs}
    <!-- 日輪（8本光線の太陽紋章）共通シンボル -->
    <g id="streak-sun-icon">
      <circle cx="0" cy="0" r="5"/>
      <line x1="0" y1="-9" x2="0" y2="-6.5"/><line x1="0" y1="6.5" x2="0" y2="9"/>
      <line x1="-9" y1="0" x2="-6.5" y2="0"/><line x1="6.5" y1="0" x2="9" y2="0"/>
      <line x1="-6.4" y1="-6.4" x2="-4.6" y2="-4.6"/><line x1="4.6" y1="4.6" x2="6.4" y2="6.4"/>
      <line x1="-6.4" y1="6.4" x2="-4.6" y2="4.6"/><line x1="4.6" y1="-4.6" x2="6.4" y2="-6.4"/>
    </g>
  </defs>

{frame_body}

  <!-- カード見出しと右側ステータス印章 -->
  <text x="22" y="32" class="font-scribe-head" font-size="21" font-weight="bold" fill="var(--ink, {theme.ink})" letter-spacing="0.8">{title_spans["base"]}</text>
  <text x="22" y="32" class="font-scribe-head" font-size="21" font-weight="bold" fill="var(--ink-glow, {theme.ink_glow})" letter-spacing="0.8" filter="url(#ink-glow)">{title_spans["glow"]}</text>
  <polygon points="0,-4 4,0 0,4 -4,0" transform="translate({star_x}, 27)" fill="{status_color}"/>
  <polygon points="0,-4.5 4.5,0 0,4.5 -4.5,0" transform="translate({star_x}, 27)" fill="{status_glow}" filter="url(#ink-glow)" opacity="0">
    <animate attributeName="opacity" values="0;1;0" keyTimes="0;0.5;1" dur="2.2s" repeatCount="indefinite"/>
  </polygon>
  <text x="444" y="31" class="font-scribe-body" font-size="14" font-weight="bold" fill="{status_color}" text-anchor="end">{status_text}</text>

  <!-- メイン指標 -->
  <text x="22" y="59" class="font-scribe-head" font-size="21" font-weight="bold" fill="var(--rubric, {theme.rubric})">Current: {current} {_unit_days(current)}</text>
  <text x="22" y="59" class="font-scribe-head" font-size="21" font-weight="bold" fill="var(--rubric-glow, {theme.rubric_glow})" filter="url(#ink-glow)" opacity="0">Current: {current} {_unit_days(current)}<animate attributeName="opacity" values="0;0;1;0;0" keyTimes="0;0.35;0.50;0.65;1" dur="7.2s" begin="0.5s" repeatCount="indefinite"/></text>
  <text x="446" y="58" class="font-scribe-body" font-size="15" font-style="italic" fill="var(--ink, {theme.ink})" text-anchor="end">Best Record: {longest} {_unit_days(longest)} ({pct:.0f}%)</text>

  <!-- 12連日輪の暦と波状オーラ発光 -->
  <line x1="24" y1="88" x2="446" y2="88" stroke="var(--ink-dim, {theme.ink_dim})" stroke-width="0.6" stroke-opacity="0.35"/>
  <g stroke-linecap="round">
{suns_base_block}
  </g>
  <g filter="url(#ink-glow)" fill="var(--ink-glow, {theme.ink_glow})" stroke="var(--ink-glow, {theme.ink_glow})" stroke-width="1.2" stroke-linecap="round">
{suns_glow_block}
  </g>

  <!-- 右端ベスト到達マーカー -->
  <line x1="446" y1="75" x2="446" y2="103" stroke="var(--rubric, {theme.rubric})" stroke-width="1.2" stroke-dasharray="2,2" stroke-opacity="0.75"/>
  <text x="446" y="113" class="font-scribe-body" font-size="12" font-style="italic" fill="var(--rubric, {theme.rubric})" text-anchor="end">Best</text>

  <!-- 下部2区画（完全透過のまま細枠と四隅ドットのみを描画する） -->
  <polygon points="22,124 224,124 224,174 22,174" fill="none" stroke="var(--ink-dim, {theme.ink_dim})" stroke-width="0.8" stroke-opacity="0.55"/>
  <circle cx="22" cy="124" r="1.2" fill="var(--rubric, {theme.rubric})"/><circle cx="224" cy="124" r="1.2" fill="var(--rubric, {theme.rubric})"/>
  <circle cx="22" cy="174" r="1.2" fill="var(--rubric, {theme.rubric})"/><circle cx="224" cy="174" r="1.2" fill="var(--rubric, {theme.rubric})"/>
  <text x="123" y="142" class="font-scribe-body" font-size="13.5" font-style="italic" fill="var(--ink-dim, {theme.ink_dim})" text-anchor="middle">Current Span</text>
  <text x="123" y="164" class="font-scribe-body" font-size="17" font-weight="bold" fill="var(--ink, {theme.ink})" text-anchor="middle">{current_span}</text>

  <polygon points="246,124 448,124 448,174 246,174" fill="none" stroke="var(--ink-dim, {theme.ink_dim})" stroke-width="0.8" stroke-opacity="0.55"/>
  <circle cx="246" cy="124" r="1.2" fill="var(--rubric, {theme.rubric})"/><circle cx="448" cy="124" r="1.2" fill="var(--rubric, {theme.rubric})"/>
  <circle cx="246" cy="174" r="1.2" fill="var(--rubric, {theme.rubric})"/><circle cx="448" cy="174" r="1.2" fill="var(--rubric, {theme.rubric})"/>
  <text x="347" y="142" class="font-scribe-body" font-size="13.5" font-style="italic" fill="var(--ink-dim, {theme.ink_dim})" text-anchor="middle">Best: {longest_span}</text>
  <text x="347" y="164" class="font-scribe-head" font-size="18.5" font-weight="bold" fill="{right_color}" text-anchor="middle">{right_value}</text>
{right_glow}
</svg>
"""


def _build_mock_days() -> list[tuple[str, int]]:
    """ローカルプレビューテスト用の連続記録モック日別データを生成する。"""
    base = datetime(2026, 10, 1)
    days: list[tuple[str, int]] = []
    for i in range(37):
        d_str = (base + timedelta(days=i)).strftime("%Y-%m-%d")
        count = 0 if i == 24 else 3
        days.append((d_str, count))
    return days


def main() -> None:
    """Streak 統計を取得（またはスナップショット／モック使用）して魔導書日輪SVGを両テーマで生成する。"""
    parser = argparse.ArgumentParser(description="Generate grimoire Vigilia Solis streak SVG (dark & light).")
    parser.add_argument("--mock", action="store_true", help="Use mock streak data for local preview.")
    parser.add_argument("--snapshot", action="store_true", help="Use bundled current snapshot data without API call.")
    args = parser.parse_args()

    if args.mock:
        days = _build_mock_days()
    elif args.snapshot:
        days = list(SNAPSHOT_DAYS)
    else:
        token = os.environ.get("GH_TOKEN")
        days = fetch_contribution_days(USERNAME, token)

    info = calculate_streaks(days)
    written = write_dual_theme_svgs(
        OUTPUT_FILENAME,
        lambda tk: build_streak_svg(info, tk),
    )
    for p in written:
        print(f"Generated: {p}")


if __name__ == "__main__":
    main()
