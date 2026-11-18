"""③ 입출차정보 부분 검증 (API 호출 없음, 이미 받은 data/raw/parking/page_*.csv 만 사용).

1) ② 시각 해석 확인: 같은 날 ③ 의 시간별 순유입(입차 − 출차)과 ② 시간당 증감 diff(h)=주차대수(h행)−(h−1행)의 상관
   가) diff(h) = (h−1)시~h시 변화   나) diff(h) = h시~(h+1)시 변화
   기준선이 튼튼한 달(3·7·8월)의 평일(공휴일 제외)만. ③ 은 표본일 수 있어 대수 비교는 하지 않고 모양(상관)만 봄.
2) KSPO DOME 공연일: 10분 단위 입차(입차시간)·출차(출차시간) 대수에서 같은 달·같은 날 유형의 공연 없는 날 중앙값을 빼고,
   초과 입차·초과 출차가 가장 큰 10분 구간(기준 시작 정시 −6~+6시간 안)을 찾아 v0 창 안에 드는지 판정.
   창의 시각 변환은 가)·나) 두 해석으로 나란히 판정.

출력: reports/parking_partial_check.md, output/parking_partial_check.json
"""
import csv
import datetime as dt
import glob
import json
import os
import re
import statistics
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from engine.config import FLOW_OFFSET, window_clock  # noqa: E402

PAT = re.compile(r"입구:(.*?), 입차시간:([\d\- :]+), 출구:(.*?), 출차시간:([\d\- :]*)$")
MIN_BASE_DAYS = 3          # 기준선 날이 이보다 적으면 '기준선 약함'
STRONG_BASE_DAYS = 10      # 이 이상이면 '기준선 튼튼'
CHECK_MONTHS = ("03", "07", "08")
INTERP = {"가": -1, "나": 0}


def load_rows():
    rows = {}
    for p in sorted(glob.glob(os.path.join(ROOT, "data", "raw", "parking", "page_*.csv"))):
        with open(p, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                rows[r["LOCAL_ID"]] = r
    out = []
    for r in rows.values():
        m = PAT.match(r["DESCRIPTION"].strip())
        if m:
            out.append((m[2].strip(), m[4].strip()))
    return out, len(rows)


def bin10(ts):
    return ts[:10], int(ts[11:13]) * 6 + int(ts[14:16]) // 10


def hhmm(b):
    return f"{b // 6:02d}:{(b % 6) * 10:02d}"


def pearson(x, y):
    mx, my = sum(x) / len(x), sum(y) / len(y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sx = sum((a - mx) ** 2 for a in x) ** 0.5
    sy = sum((b - my) ** 2 for b in y) ** 0.5
    return sxy / (sx * sy) if sx and sy else None


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    recs, n_unique = load_rows()
    with open(os.path.join(ROOT, "output", "rules_v0.json"), encoding="utf-8") as f:
        rules = json.load(f)
    w_in, w_out = rules["창"]["유입"]["상대 시각 범위"], rules["창"]["퇴장"]["상대 시각 범위"]

    holidays, hourly = set(), defaultdict(dict)
    with open(os.path.join(ROOT, "data", "interim", "linked_hourly_2025.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            hourly[r["일시"][:10]][int(r["일시"][11:13])] = int(r["주차대수"])
            if r["휴일"].strip():
                holidays.add(r["일시"][:10])
    events = defaultdict(list)
    with open(os.path.join(ROOT, "data", "agg", "event_days_2025.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            events[r["날짜"]].append(r)

    def dtype(d):
        return "휴무일" if dt.date.fromisoformat(d).weekday() >= 5 or d in holidays else "평일"

    ent, ext = defaultdict(Counter), defaultdict(Counter)
    ent_h, ext_h = defaultdict(Counter), defaultdict(Counter)
    per_day = Counter()
    for i, o in recs:
        d, b = bin10(i)
        ent[d][b] += 1
        ent_h[d][b // 6] += 1
        per_day[d] += 1
        if o:
            d2, b2 = bin10(o)
            ext[d2][b2] += 1
            ext_h[d2][b2 // 6] += 1
    days = sorted(per_day)
    result = {"페이지 수": len(glob.glob(os.path.join(ROOT, "data", "raw", "parking", "page_*.csv"))),
              "고유 행": n_unique, "입차일 범위": [days[0], days[-1]]}

    # ---------- 1) ② 시각 해석 확인 ----------
    corr = []
    for d in days:
        if d[5:7] not in CHECK_MONTHS or dtype(d) != "평일" or len(hourly.get(d, {})) < 24:
            continue
        net = {h: ent_h[d][h] - ext_h[d][h] for h in range(24)}
        diff = {h: hourly[d][h] - hourly[d][h - 1] for h in range(1, 24)}
        ga = pearson([diff[h] for h in range(1, 24)], [net[h - 1] for h in range(1, 24)])
        na = pearson([diff[h] for h in range(1, 24)], [net[h] for h in range(1, 24)])
        exact = sum(1 for h in range(1, 24) if abs(diff[h] - net[h]) <= 3)
        corr.append({"날짜": d, "③ 행": per_day[d], "가)": ga, "나)": na, "나) 차이 3대 이내 시간 수": exact})
    by_m = {}
    for m in CHECK_MONTHS:
        sub = [c for c in corr if c["날짜"][5:7] == m]
        if sub:
            by_m[m] = {"날 수": len(sub), "가) 평균": statistics.mean(c["가)"] for c in sub),
                       "나) 평균": statistics.mean(c["나)"] for c in sub),
                       "나)>가) 날 수": sum(1 for c in sub if c["나)"] > c["가)"]),
                       "③ 하루 행 중앙값": statistics.median(c["③ 행"] for c in sub),
                       "나) 차이 3대 이내 시간 비율": sum(c["나) 차이 3대 이내 시간 수"] for c in sub) / (23 * len(sub))}
    allm = {"날 수": len(corr), "가) 평균": statistics.mean(c["가)"] for c in corr),
            "나) 평균": statistics.mean(c["나)"] for c in corr),
            "나)>가) 날 수": sum(1 for c in corr if c["나)"] > c["가)"])}
    result["② 시각 해석 확인"] = {"날짜별": corr, "월별": by_m, "전체": allm}

    L = ["# ③ 입출차정보 부분 검증\n",
         "`validate_parking_partial.py` 가 받은 페이지만으로 만든 문서입니다(API 추가 호출 없음).\n",
         "## 받은 데이터\n",
         f"- 페이지 {result['페이지 수']}개, 고유 행 {n_unique:,}개. 입차일 범위 {days[0]} ~ {days[-1]} ({len(days)}일).",
         "- 월별 하루 행 수(중앙값): " + ", ".join(
             f"{m}월 {statistics.median([per_day[d] for d in days if d[5:7] == m]):,.0f}행({sum(1 for d in days if d[5:7] == m)}일)"
             for m in sorted({d[5:7] for d in days})),
         "- 8월은 ② 시간당 증감과 ③ 순유입이 대수까지 거의 같아 그날 전체가 들어온 것으로 보임. 다른 달은 일부만 받음.\n",
         "## 1. ② 시각 해석 확인\n",
         "- 가) ② h행 − (h−1)행 = (h−1)시~h시 변화 / 나) = h시~(h+1)시 변화. ③ 시간별 순유입(입차 − 출차)과의 피어슨 상관.\n",
         "| 달 | 날 수 | ③ 하루 행(중앙값) | 가) 평균 상관 | 나) 평균 상관 | 나)가 더 높은 날 | 나) ②·③ 차이 3대 이내 시간 비율 |",
         "|---|---|---|---|---|---|---|"]
    for m, v in by_m.items():
        L.append(f"| {int(m)}월 평일 | {v['날 수']} | {v['③ 하루 행 중앙값']:,.0f} | {v['가) 평균']:.3f} | {v['나) 평균']:.3f} | "
                 f"{v['나)>가) 날 수']}/{v['날 수']} | {v['나) 차이 3대 이내 시간 비율']:.0%} |")
    L.append(f"| 전체 | {allm['날 수']} | - | {allm['가) 평균']:.3f} | {allm['나) 평균']:.3f} | "
             f"{allm['나)>가) 날 수']}/{allm['날 수']} | - |")
    L += ["", "<details><summary>날짜별 상관</summary>\n", "| 날짜 | ③ 행 | 가) | 나) |", "|---|---|---|---|"]
    L += [f"| {c['날짜']} | {c['③ 행']:,} | {c['가)']:.3f} | {c['나)']:.3f} |" for c in corr]
    L += ["\n</details>\n"]

    # ---------- 2) KSPO DOME 공연일 창 판정 ----------
    L += ["## 2. KSPO DOME 공연일 창 판정\n",
          "- 기준선: 같은 달·같은 날 유형의 공연 없는 날의 10분 구간별 중앙값. 피크는 기준 시작 정시 −6~+6시간 안에서 찾음.",
          "- 창: v0 상대 시각 범위(유입 {}, 퇴장 {})를 가)·나) 두 해석으로 시각에 옮겨 판정. 엔진 현재 해석: {}.\n".format(
              w_in, w_out, "나)" if FLOW_OFFSET == 0 else "가)"),
          "| 날짜 | 날 유형 | ③ 행 | 기준선 날 | 시작 | 초과 입차 최대 | 시작 대비 | 유입 창 가)→나) | 초과 출차 최대 | 시작 대비 | 퇴장 창 가)→나) | 비고 |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    judged = []
    for d in days:
        kspo = [e for e in events.get(d, []) if "KSPO" in e["공연장명"] and e["시작 시각"]]
        if not kspo:
            continue
        st = min(kspo, key=lambda e: e["시작 시각"])["시작 시각"]
        sh, sm = map(int, st.split(":"))
        s, start_min, t = sh, sh * 60 + sm, dtype(d)
        base_days = [x for x in days if x[5:7] == d[5:7] and x not in events and dtype(x) == t]
        if not base_days:
            L.append(f"| {d} | {t} | {per_day[d]:,} | 0 | {st} | - | - | - | - | - | - | 기준선 없음 |")
            judged.append({"날짜": d, "기준선 날": 0})
            continue
        bins = range(max(0, (s - 6) * 6), min(143, (s + 6) * 6 + 5) + 1)
        base_e = {b: statistics.median([ent[x][b] for x in base_days]) for b in bins}
        base_x = {b: statistics.median([ext[x][b] for x in base_days]) for b in bins}
        b_in = max(bins, key=lambda b: (ent[d][b] - base_e[b], -b))
        b_out = max(bins, key=lambda b: (ext[d][b] - base_x[b], -b))
        j = {"날짜": d, "날 유형": t, "기준선 날": len(base_days), "시작": st,
             "초과 입차 최대 구간": hhmm(b_in), "입차 시작 대비 분": b_in * 10 - start_min,
             "초과 출차 최대 구간": hhmm(b_out), "출차 시작 대비 분": b_out * 10 - start_min}
        for name, off in INTERP.items():
            i0, i1 = window_clock(s, w_in, off)
            o0, o1 = window_clock(s, w_out, off)
            j[f"유입 {name}"] = i0 * 6 <= b_in < i1 * 6
            j[f"퇴장 {name}"] = o0 * 6 <= b_out < o1 * 6
        judged.append(j)
        mark = lambda x: "안" if x else "밖"  # noqa: E731
        note = f"기준선 약함({len(base_days)}일)" if len(base_days) < MIN_BASE_DAYS else ""
        L.append(f"| {d} | {t} | {per_day[d]:,} | {len(base_days)} | {st} | {hhmm(b_in)}~ (+{ent[d][b_in] - base_e[b_in]:.0f}) | "
                 f"{j['입차 시작 대비 분']:+d}분 | {mark(j['유입 가'])}→{mark(j['유입 나'])} | "
                 f"{hhmm(b_out)}~ (+{ext[d][b_out] - base_x[b_out]:.0f}) | {j['출차 시작 대비 분']:+d}분 | "
                 f"{mark(j['퇴장 가'])}→{mark(j['퇴장 나'])} | {note} |")
    strong = [j for j in judged if j["기준선 날"] >= STRONG_BASE_DAYS]
    summ = {name: {"유입": sum(j[f"유입 {name}"] for j in strong), "퇴장": sum(j[f"퇴장 {name}"] for j in strong)}
            for name in INTERP}
    result["KSPO 공연일 판정"] = judged
    result["기준선 튼튼한 날 요약"] = {"날 수": len(strong), **summ}
    L += ["",
          f"- 기준선 날 {STRONG_BASE_DAYS}일 이상인 KSPO DOME 공연일 {len(strong)}일(모두 평일): "
          f"가) 유입 {summ['가']['유입']}/{len(strong)}, 퇴장 {summ['가']['퇴장']}/{len(strong)} → "
          f"나) 유입 {summ['나']['유입']}/{len(strong)}, 퇴장 {summ['나']['퇴장']}/{len(strong)}.",
          f"- 기준선 없음 {sum(1 for j in judged if j['기준선 날'] == 0)}일(7~8월 휴무일은 같은 달에 공연 없는 휴무일이 없음), "
          f"기준선 {MIN_BASE_DAYS}일 미만 {sum(1 for j in judged if 0 < j['기준선 날'] < MIN_BASE_DAYS)}일.",
          "- 8월 외에는 ③ 이 하루의 일부라서 초과 대수는 표본 안에서의 차이임. 비교는 같은 달 안에서만 의미가 있음."]
    with open(os.path.join(ROOT, "reports", "parking_partial_check.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    with open(os.path.join(ROOT, "output", "parking_partial_check.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("\n".join(x for x in L if not x.startswith("| 2025")))


if __name__ == "__main__":
    main()
