"""2. 공연일 특징 추출.

상대 시각(rel) = 시각(h) − 기준 시작 시각의 정시(floor). 예: 19:30 시작 → 기준 19시.
유입·유출 피크 시각 h 는 diff(h) 의 행 시각이며, h시~(h+1)시 사이의 흐름을 뜻합니다(config.FLOW_OFFSET).
"""
import math

from .baseline import diffs
from .config import PEAK_SEARCH_REL
from .data import day_type


def reference_start(perfs):
    """그날 KSPO DOME 공연이 있으면 그 시작 시각, 없으면 가장 이른 시작 시각. (시각 float, 공연 dict)"""
    timed = [p for p in perfs if p["start"] is not None]
    if not timed:
        return None, None
    kspo = [p for p in timed if p["is_kspo"]]
    pick = min(kspo or timed, key=lambda p: (p["start"], p["name"]))
    return pick["start"], pick


def day_features(day, day_counts, base, perfs, holidays):
    t = day_type(day, holidays)
    if t not in base:
        return None
    start, ref = reference_start(perfs)
    if start is None:
        return None
    s = math.floor(start)
    lvl, dif = base[t]["level"], base[t]["diff"]
    excess = {h: day_counts[h] - lvl[h] for h in range(24)}
    d = diffs(day_counts)
    ex_flow = {h: d[h] - dif[h] for h in range(1, 24)}
    h_max = max(range(24), key=lambda h: (excess[h], -h))
    # 유입·퇴장 피크는 기준 시작 정시 −6 ~ +6시간 안에서만 찾음 (diff 는 1~23시만 있음)
    search = [h for h in range(max(1, s + PEAK_SEARCH_REL[0]), min(23, s + PEAK_SEARCH_REL[1]) + 1)]
    h_in = max(search, key=lambda h: (ex_flow[h], -h))
    h_out = min(search, key=lambda h: (ex_flow[h], h))
    return {
        "날짜": day,
        "월": int(day[5:7]),
        "날 유형": t,
        "공연 수": len(perfs),
        "KSPO 포함": any(p["is_kspo"] for p in perfs),
        "기준 공연": ref["name"],
        "기준 시작 시각": start,
        "기준 시작 정시": s,
        "기준 시작 출처": ref["start_src"],
        "초과 주차대수 최대": excess[h_max],
        "초과 주차대수 최대 시각": h_max,
        "초과 유입 최대 시각": h_in,
        "초과 유입 상대 시각": h_in - s,
        "초과 유입 크기": ex_flow[h_in],
        "초과 유출 최소 시각": h_out,
        "초과 유출 상대 시각": h_out - s,
        "초과 유출 크기": ex_flow[h_out],
    }


def extract_features(counts, days, base, event_days, holidays):
    out, skipped = [], []
    for day in days:
        if day not in event_days:
            continue
        f = day_features(day, counts[day], base, event_days[day], holidays)
        (out.append(f) if f else skipped.append(day))
    return out, skipped
