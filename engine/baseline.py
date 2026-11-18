"""1. 기준선: 공연 없는 날로 날 유형·시간대별 주차대수 중앙값과 시간당 증감 중앙값을 만듭니다.

시간당 증감 diff(h) = 주차대수(h행) − 주차대수(h−1행), h = 1..23 (같은 날 안에서만).
③ 원자료 대조 결과 diff(h) 는 h시~(h+1)시 사이의 순유입(+)·순유출(−)입니다(config.FLOW_OFFSET).
"""
from collections import defaultdict

from .data import day_type
from .stats import median


def diffs(day_counts):
    return {h: day_counts[h] - day_counts[h - 1] for h in range(1, 24)}


def build_baseline(counts, days, perf_days, holidays):
    """days 중 공연 없는 날로 기준선 생성. 반환: {날 유형: {'level': {h: v}, 'diff': {h: v}, 'n_days': n, 'days': [...]}}"""
    groups = defaultdict(list)
    for d in days:
        if d not in perf_days:
            groups[day_type(d, holidays)].append(d)
    out = {}
    for t in sorted(groups):
        ds = groups[t]
        out[t] = {
            "n_days": len(ds),
            "days": ds,
            "level": {h: median([counts[d][h] for d in ds]) for h in range(24)},
            "diff": {h: median([diffs(counts[d])[h] for d in ds]) for h in range(1, 24)},
        }
    return out
