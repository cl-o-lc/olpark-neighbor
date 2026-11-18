"""5. 다가오는 공연 예보. output/rules_v0.json 과 KOPIS 다가오는 공연 표, 공휴일 설정만 읽습니다.

창 표기: 규칙의 상대 시각 범위 [lo, hi] 를 config.window_clock 으로 흐름 구간(정시~정시)으로 바꿔 씁니다.
모든 시각은 정시(1시간 단위)로만 씁니다. 시작 시각도 정시로 내림해 'N시'로 씁니다.
"""
import datetime as dt
import json
import math

from .config import DISPLAY_MIN_EXIT_HIT, GRADE_LABELS, window_clock
from .data import load_holidays_upcoming, load_kopis
from .rules import group_key, group_label


def _hh(h):
    return f"{h:02d}시" if h < 24 else f"익일 {h - 24:02d}시"


def _hhmm(x):
    """KOPIS 원래 시작 시각 표기 (19.5 → '19:30')"""
    h, m = int(x), int(round((x - int(x)) * 60))
    return f"{h:02d}:{m:02d}"


def _round10(x):
    return int(round(x / 10.0)) * 10


def build_forecast(rules, upcoming_path, holidays_path, start, end):
    kopis = load_kopis(upcoming_path)
    holidays = load_holidays_upcoming(holidays_path)
    cov = rules["예보 대상 공연장·장르"]
    method = rules["확정 등급 기준"]
    grade_map = rules["등급 후보"][method]["그룹별 등급"]
    grade_desc = rules["등급 후보"][method]["설명"]
    w_in, w_out = rules["창"]["유입"]["상대 시각 범위"], rules["창"]["퇴장"]["상대 시각 범위"]

    days = sorted({d for r in kopis for d in r["_sched"] if start <= d <= end})
    out = []
    for day in days:
        perfs = []
        for r in kopis:
            if day not in r["_sched"]:
                continue
            key = f"{r['공연장명']}|{r['장르']}"
            c = cov.get(key)
            included = bool(c and c["예보 대상"])
            reason = ("" if included else
                      "2025년 같은 공연장·장르 기록 없음" if not c else
                      f"2025년 같은 공연장·장르 회차 중 ② 표기 {c['표기율']:.0%}로 낮음")
            perfs.append({
                "공연명": r["공연명"],
                "공연장": r["공연장명"],
                "장르": r["장르"],
                "시작 시각": _hhmm(r["_sched"][day][0]),  # KOPIS 원래 값. 창 계산은 정시 내림 값 사용
                "_start": r["_sched"][day][0],
                "등급 계산 포함": included,
                "제외 이유": reason,
            })
        perfs.sort(key=lambda p: (not p["등급 계산 포함"], p["_start"], p["공연명"]))
        wd = dt.date.fromisoformat(day).weekday()
        dtype = "휴무일" if wd >= 5 or day in holidays else "평일"
        inc = [p for p in perfs if p["등급 계산 포함"]]
        entry = {"날짜": day, "요일": "월화수목금토일"[wd], "날 유형": dtype}
        if day in holidays:
            entry["공휴일"] = holidays[day]
        if inc:
            kspo = [p for p in inc if "KSPO" in p["공연장"]]
            ref = min(kspo or inc, key=lambda p: (p["_start"], p["공연명"]))
            s = math.floor(ref["_start"])
            gk = group_key(bool(kspo), len(inc))
            g = rules["그룹"].get(gk)
            entry.update({"기준 공연": ref["공연명"], "그룹": group_label(gk)})
            grade = grade_map.get(gk)
            if not g or grade is None:
                entry.update({"등급": "근거 없음", "근거": "2025년에 같은 그룹의 공연일이 없음"})
            elif grade == GRADE_LABELS[0]:
                # 그룹 중앙값 등급이 가장 낮은 단계 → '영향 작음' (2026-11-19 결정)
                entry.update({"등급": "영향 작음", "등급 기준": grade_desc,
                              "근거": "2025년 비슷한 날은 공연에 따른 차량 변화가 작거나 시각이 일정하지 않았음"})
            else:
                n = _round10(g["초과 주차대수 중앙값"])
                entry.update({"등급": grade, "등급 기준": grade_desc,
                              "비슷한 날 평소보다 늘어난 주차대수(중앙값)": f"약 {n:,}대"})
                if g["퇴장 창 적중"] / g["공연일 수"] < DISPLAY_MIN_EXIT_HIT:
                    # 퇴장 적중률이 낮은 그룹은 창을 넣지 않음 (2026-11-19 결정)
                    entry["근거"] = f"2025년 비슷한 날은 평소보다 차량이 약 {n:,}대 늘었지만, 몰리는 시각은 일정하지 않았음"
                else:
                    entry.update({
                        "유입 집중 창": "{}~{}".format(*map(_hh, window_clock(s, w_in))),
                        "퇴장 집중 창": "{}~{}".format(*map(_hh, window_clock(s, w_out))),
                        "근거": (f"2025년 비슷한 날({g['이름']}) {g['공연일 수']}일 중 "
                               f"{g['퇴장 창 적중']}일이 이 퇴장 창 안에서 퇴장 피크, "
                               f"{g['유입 창 적중']}일이 이 유입 창 안에서 유입 피크"),
                    })
        else:
            entry.update({"등급": "해당 없음",
                          "근거": "2025년 기록상 주차 영향이 확인된 공연장·장르의 공연이 없는 날"})
        entry["공연 목록"] = [{k: v for k, v in p.items() if not k.startswith("_")} for p in perfs]
        out.append(entry)
    return {
        "생성 기준": {"규칙 버전": rules["버전"], "등급 기준": grade_desc,
                  "기간": [start, end],
                  "시각 표기": "공연 시작 시각은 KOPIS 원래 값, 유입·퇴장 창은 정시 단위(시작 시각을 정시로 내려 계산)",
                  "창 해석": "유입·퇴장 집중 창은 그 시간 동안 차량 유입·퇴장이 평소보다 가장 많이 몰리는 구간"},
        "예보": out,
    }


def write_forecast(rules_path, upcoming_path, holidays_path, out_path, start, end):
    with open(rules_path, encoding="utf-8") as f:
        rules = json.load(f)
    fc = build_forecast(rules, upcoming_path, holidays_path, start, end)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(fc, f, ensure_ascii=False, indent=2)
    return fc
