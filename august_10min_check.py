"""8월 ③ 원자료로 만든 10분 단위 검증 자료 (API 호출 없음).

- 받아 둔 ③ 중 하루 전체가 들어온 8월 날짜만 사용. '전체가 들어옴'은 그날 ② 시간당 증감과 ③ 시간별 '입차 − 출차'를
  비교할 수 있는 시간대가 20개 이상이고 그중 90% 이상이 3대 이내로 같은 날로 판정(② 는 ③ 을 집계한 값으로 확인됨).
- 자정을 넘는 퇴장을 보려고 다음 날 0~2시 구간을 이어 붙여 6시~26시(다음 날 2시)까지 그리고 찾음.
- 대상: 8월 공연일 중 v0 이 창을 표시하는 그룹(KSPO DOME 포함)의 날.
- 기준선: 같은 달(8월)·같은 날 유형의 공연 없는 날 10분 구간별 중앙값. 없으면 원 곡선만 그리고 '기준선 없음' 표시.
- 피크: 기준 시작 정시 −6~+6시간 안에서 초과 입차·초과 출차가 가장 큰 10분 구간. 이 날짜들은 전수이므로 실제 대수.
- 창: output/rules_v0.json 의 상대 시각 범위를 engine.config.window_clock(나 해석)으로 시각에 옮김.

출력: reports/august_10min_check.md, reports/figures/aug10_YYYY-MM-DD.png
"""
import csv
import datetime as dt
import glob
import json
import math
import os
import re
import statistics
import sys
from collections import Counter, defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from engine.config import window_clock  # noqa: E402

PAT = re.compile(r"입구:(.*?), 입차시간:([\d\- :]+), 출구:(.*?), 출차시간:([\d\- :]*)$")
FIG_DIR = os.path.join(ROOT, "reports", "figures")
MONTH = "2025-08"
NB = 156  # 10분 구간 수: 0시 ~ 26시(다음 날 2시)

# 색: 실제 = 범주 1번(파랑), 기준선 = 중립 회색, 창 = 아주 옅은 파랑, 글자는 텍스트 색
C_ACTUAL, C_BASE, C_WIN = "#2a78d6", "#8a8984", "#cde2fb"
C_TEXT, C_TEXT2, C_GRID, C_SURF = "#0b0b0b", "#52514e", "#e6e5e1", "#fcfcfb"


def setup_font():
    for name, path in (("Malgun Gothic", r"C:\Windows\Fonts\malgun.ttf"),):
        if os.path.exists(path):
            font_manager.fontManager.addfont(path)
            plt.rcParams["font.family"] = name
            break
    plt.rcParams["axes.unicode_minus"] = False


def hhmm(b):
    """10분 구간 번호 → 'HH:MM'. 24시 이후는 '익일 HH:MM'."""
    h, m = b // 6, (b % 6) * 10
    return f"{h:02d}:{m:02d}" if h < 24 else f"익일 {h - 24:02d}:{m:02d}"


def load():
    rows = {}
    for p in sorted(glob.glob(os.path.join(ROOT, "data", "raw", "parking", "page_*.csv"))):
        with open(p, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                rows[r["LOCAL_ID"]] = r
    ent, ext = defaultdict(Counter), defaultdict(Counter)
    ent_h, ext_h = defaultdict(Counter), defaultdict(Counter)
    for r in rows.values():
        m = PAT.match(r["DESCRIPTION"].strip())
        if not m:
            continue
        i, o = m[2].strip(), m[4].strip()
        b = int(i[11:13]) * 6 + int(i[14:16]) // 10
        ent[i[:10]][b] += 1
        ent_h[i[:10]][b // 6] += 1
        if o:
            b2 = int(o[11:13]) * 6 + int(o[14:16]) // 10
            ext[o[:10]][b2] += 1
            ext_h[o[:10]][b2 // 6] += 1
    return ent, ext, ent_h, ext_h


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    setup_font()
    os.makedirs(FIG_DIR, exist_ok=True)
    ent, ext, ent_h, ext_h = load()
    with open(os.path.join(ROOT, "output", "rules_v0.json"), encoding="utf-8") as f:
        rules = json.load(f)
    w_in, w_out = rules["창"]["유입"]["상대 시각 범위"], rules["창"]["퇴장"]["상대 시각 범위"]

    hourly, holidays = defaultdict(dict), {}
    with open(os.path.join(ROOT, "data", "interim", "linked_hourly_2025.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            hourly[r["일시"][:10]][int(r["일시"][11:13])] = int(r["주차대수"])
            if r["휴일"].strip():
                holidays[r["일시"][:10]] = r["휴일"].strip()
    events = defaultdict(list)
    with open(os.path.join(ROOT, "data", "agg", "event_days_2025.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            events[r["날짜"]].append(r)

    def dtype(d):
        return "휴무일" if dt.date.fromisoformat(d).weekday() >= 5 or d in holidays else "평일"

    def complete(d):
        hs = hourly.get(d, {})
        pairs = [h for h in range(1, 24) if h in hs and h - 1 in hs]
        ok = sum(1 for h in pairs if abs((hs[h] - hs[h - 1]) - (ent_h[d][h] - ext_h[d][h])) <= 3)
        return len(pairs) >= 20 and ok >= 0.9 * len(pairs)

    def nxt(d):
        return (dt.date.fromisoformat(d) + dt.timedelta(days=1)).isoformat()

    def series(cnt, d):
        """0시~26시 10분 구간 값. 24시 이후는 다음 날 0~2시(다음 날 데이터가 없으면 None)."""
        has_next = nxt(d) in ent
        return [cnt[d][b] if b < 144 else (cnt[nxt(d)][b - 144] if has_next else None) for b in range(NB)]

    aug = sorted(d for d in ent if d.startswith(MONTH))
    full = [d for d in aug if complete(d)]
    targets = [d for d in full if any("KSPO" in e["공연장명"] and e["시작 시각"] for e in events.get(d, []))]
    base_pool = {t: [d for d in full if d not in events and dtype(d) == t] for t in ("평일", "휴무일")}

    table = []
    for d in targets:
        t = dtype(d)
        kspo = [e for e in events[d] if "KSPO" in e["공연장명"] and e["시작 시각"]]
        st = min(kspo, key=lambda e: e["시작 시각"])["시작 시각"]
        sh, sm = map(int, st.split(":"))
        s, start_min = sh, sh * 60 + sm
        (i0, i1), (o0, o1) = window_clock(s, w_in), window_clock(s, w_out)
        base = base_pool[t]
        se, sx = series(ent, d), series(ext, d)

        def med(cnt, b):
            vals = [v for v in (series(cnt, x)[b] for x in base) if v is not None]
            return statistics.median(vals) if vals else None

        be = {b: med(ent, b) for b in range(NB)} if base else None
        bx = {b: med(ext, b) for b in range(NB)} if base else None
        search = [b for b in range(max(0, (s - 6) * 6), min(NB - 1, (s + 6) * 6 + 5) + 1)
                  if se[b] is not None and (not base or (be[b] is not None and bx[b] is not None))]
        row = {"다음 날 이어 붙임": nxt(d) in ent, "날짜": d, "요일": "월화수목금토일"[dt.date.fromisoformat(d).weekday()], "날 유형": t,
               "공휴일": holidays.get(d, ""), "KSPO 공연": kspo[0]["공연명"], "시작": st,
               "공연 수": len(events[d]), "기준선 날": len(base),
               "유입 창": f"{i0:02d}:00~{i1:02d}:00", "퇴장 창": f"{o0:02d}:00~{o1:02d}:00",
               "입차 합계": sum(ent[d].values()), "출차 합계": sum(ext[d].values())}
        if base:
            b_in = max(search, key=lambda b: (se[b] - be[b], -b))
            b_out = max(search, key=lambda b: (sx[b] - bx[b], -b))
            row.update({
                "초과 입차 최대 구간": f"{hhmm(b_in)}~{hhmm(b_in + 1)}", "입차 시작 대비 분": b_in * 10 - start_min,
                "유입 창 안": i0 * 6 <= b_in < i1 * 6, "초과 입차 대수": se[b_in] - be[b_in],
                "초과 출차 최대 구간": f"{hhmm(b_out)}~{hhmm(b_out + 1)}", "출차 시작 대비 분": b_out * 10 - start_min,
                "퇴장 창 안": o0 * 6 <= b_out < o1 * 6, "초과 출차 대수": sx[b_out] - bx[b_out],
            })
        else:
            b_in = b_out = None
        table.append(row)
        row["그림"] = f"figures/aug10_{d}.png"
        draw(d, row, se, sx, be, bx, start_min, (i0, i1), (o0, o1), b_in, b_out)

    write_md(table, full, aug, base_pool, w_in, w_out)
    for r in table:
        print(r["날짜"], r["날 유형"], r["시작"], r.get("초과 입차 최대 구간", "기준선 없음"), r.get("유입 창 안", ""),
              r.get("초과 출차 최대 구간", ""), r.get("퇴장 창 안", ""))


def draw(d, row, e, x, be, bx, start_min, win_in, win_out, b_in, b_out):
    xs = [b * 10 / 60 for b in range(NB)]
    fig, axes = plt.subplots(2, 1, figsize=(10, 6.2), sharex=True, dpi=130)
    fig.patch.set_facecolor(C_SURF)
    title = (f"{d}({row['요일']}) {row['날 유형']}{' · ' + row['공휴일'] if row['공휴일'] else ''} · "
             f"KSPO DOME {row['시작']} 시작 · 공연 {row['공연 수']}개")
    fig.suptitle(title, x=0.01, ha="left", fontsize=12, color=C_TEXT)
    for ax, (label, cnt, base, win, peak, wname) in zip(axes, (
            ("입차", e, be, win_in, b_in, "v0 유입 창"), ("출차", x, bx, win_out, b_out, "v0 퇴장 창"))):
        ax.set_facecolor(C_SURF)
        ax.axvspan(win[0], win[1], color=C_WIN, alpha=0.6, lw=0, label=wname)
        if base:
            ax.plot(xs, [float("nan") if base[b] is None else base[b] for b in range(NB)], color=C_BASE, lw=1.3,
                    ls=(0, (4, 3)),
                    label=f"기준선(8월 공연 없는 {row['날 유형']} {row['기준선 날']}일 중앙값)")
        ax.plot(xs, [float("nan") if cnt[b] is None else cnt[b] for b in range(NB)], color=C_ACTUAL, lw=2,
                label=f"{label} 실제")
        ax.axvline(24, color=C_GRID, lw=1)
        ax.axvline(start_min / 60, color=C_TEXT2, lw=1, ls=(0, (2, 2)))
        ax.text(start_min / 60, 1.0, " 시작", transform=ax.get_xaxis_transform(), va="top", ha="left",
                fontsize=9, color=C_TEXT2)
        if peak is not None and base:
            px, py = peak * 10 / 60 + 5 / 60, cnt[peak]
            ax.plot([px], [py], marker="o", ms=6, color=C_ACTUAL, mec=C_SURF, mew=2)
            right = px > 22
            ax.annotate(f"초과 최대 {hhmm(peak)}~ +{cnt[peak] - base[peak]:.0f}대", (px, py),
                        xytext=(-6 if right else 6, 6), textcoords="offset points", fontsize=9, color=C_TEXT,
                        ha="right" if right else "left")
        if not base:
            ax.text(0.01, 0.95, "기준선 없음(8월에 공연 없는 같은 유형의 날이 없음)", transform=ax.transAxes,
                    va="top", fontsize=9, color=C_TEXT2)
        ax.set_ylabel(f"{label} 대수 / 10분", color=C_TEXT2, fontsize=9)
        ax.grid(axis="y", color=C_GRID, lw=0.8)
        ax.set_axisbelow(True)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            ax.spines[sp].set_color(C_GRID)
        ax.tick_params(colors=C_TEXT2, labelsize=9)
        ax.set_ylim(bottom=0)
        ax.legend(loc="upper left", bbox_to_anchor=(0, 0.88) if not base else (0, 1), frameon=False, fontsize=8.5,
                  labelcolor=C_TEXT2)
    axes[1].set_xlim(6, 26)
    axes[1].set_xticks(range(6, 27, 2))
    axes[1].set_xticklabels([f"{h}시" if h < 24 else f"익일 {h - 24}시" for h in range(6, 27, 2)])
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(os.path.join(FIG_DIR, f"aug10_{d}.png"), facecolor=C_SURF)
    plt.close(fig)


def write_md(table, full, aug, base_pool, w_in, w_out):
    L = ["# 8월 10분 단위 검증 (③ 원자료)\n",
         "`august_10min_check.py` 가 받아 둔 ③ 페이지만으로 만든 문서입니다(API 호출 없음).\n",
         "## 기준\n",
         f"- 받아 둔 8월 날짜 {len(aug)}일 중 하루 전체가 들어온 날 {len(full)}일 사용"
         " (② 시간당 증감과 ③ '입차 − 출차'가 23개 시간대 중 21개 이상에서 3대 이내로 같은 날).",
         "- 대상: 이 중 KSPO DOME 공연일(v0 이 창을 표시하는 그룹).",
         f"- 기준선: 8월 공연 없는 평일 {len(base_pool['평일'])}일 / 휴무일 {len(base_pool['휴무일'])}일의 10분 구간별 중앙값.",
         f"- v0 창(나 해석, 정시 단위): 유입 = 시작 정시 {w_in[0]:+d}시 ~ {w_in[1] + 1:+d}시, "
         f"퇴장 = 시작 정시 {w_out[0]:+d}시 ~ {w_out[1] + 1:+d}시.",
         "- 피크는 기준 시작 정시 −6~+6시간 안에서 찾음. 이 날들은 전수이므로 초과 대수는 실제 대수(10분당).",
         "- 출차는 출차시간 기준. 자정 이후 퇴장을 보려고 다음 날 0~2시를 이어 붙여 26시(다음 날 2시)까지 봄"
         "(다음 날 ③ 이 없으면 24시에서 끊김).",
         "- 8월 1일은 ③ 출차가 ② 와 맞지 않아 제외(7월 31일에 들어온 차가 7월 데이터에 일부만 있음).\n",
         "## 날짜별 결과\n",
         "| 날짜 | 유형 | 시작 | 기준선 날 | 초과 입차 최대 | 시작 대비 | 유입 창 안 | 초과 입차 | 초과 출차 최대 | 시작 대비 | 퇴장 창 안 | 초과 출차 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    ok = lambda v: "안" if v else "밖"  # noqa: E731
    for r in table:
        typ = r["날 유형"] + (f"({r['공휴일']})" if r["공휴일"] else "")
        if r["기준선 날"]:
            L.append(f"| {r['날짜']}({r['요일']}) | {typ} | {r['시작']} | {r['기준선 날']} | {r['초과 입차 최대 구간']} | "
                     f"{r['입차 시작 대비 분']:+d}분 | {ok(r['유입 창 안'])} | +{r['초과 입차 대수']:.0f}대 | "
                     f"{r['초과 출차 최대 구간']} | {r['출차 시작 대비 분']:+d}분 | {ok(r['퇴장 창 안'])} | +{r['초과 출차 대수']:.0f}대 |")
        else:
            L.append(f"| {r['날짜']}({r['요일']}) | {typ} | {r['시작']} | 0 | 기준선 없음 | - | - | - | - | - | - | - |")
    judged = [r for r in table if r["기준선 날"]]
    L += ["",
          f"- 기준선이 있는 {len(judged)}일: 초과 입차 최대가 유입 창 안 {sum(r['유입 창 안'] for r in judged)}일, "
          f"초과 출차 최대가 퇴장 창 안 {sum(r['퇴장 창 안'] for r in judged)}일.",
          f"- 기준선 없음 {len(table) - len(judged)}일(휴무일·공휴일): 원 곡선과 창만 그림.\n",
          "## 그래프\n",
          "위 칸 입차, 아래 칸 출차. 파란 선 = 실제 10분당 대수, 회색 점선 = 기준선, 옅은 파란 띠 = v0 창, 세로 점선 = 공연 시작.\n"]
    for r in table:
        L.append(f"### {r['날짜']}({r['요일']}) {r['날 유형']} · {r['KSPO 공연'][:40]} {r['시작']}\n")
        L.append(f"![{r['날짜']}]({r['그림']})\n")
    with open(os.path.join(ROOT, "reports", "august_10min_check.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
