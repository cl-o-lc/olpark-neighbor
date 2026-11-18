"""입력 파일 읽기와 날 유형 판정."""
import csv
import datetime as dt
import json
from collections import defaultdict

from .config import HOURS_PER_DAY, KSPO_KEYWORD


def _read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load_hourly(path):
    """{날짜: {시(int): 주차대수(int)}}, {날짜: 휴일명}"""
    counts, holidays = defaultdict(dict), {}
    for r in _read_csv(path):
        day, hour = r["일시"][:10], int(r["일시"][11:13])
        counts[day][hour] = int(r["주차대수"])
        if r["휴일"].strip():
            holidays[day] = r["휴일"].strip()
    return dict(counts), holidays


def full_days(counts):
    return sorted(d for d, hs in counts.items() if len(hs) == HOURS_PER_DAY)


def day_type(day, holidays):
    """'휴무일'(토·일·공휴일) 또는 '평일'"""
    return "휴무일" if dt.date.fromisoformat(day).weekday() >= 5 or day in holidays else "평일"


def parse_hhmm(s):
    """'19:30' → 19.5, 빈 값 → None"""
    if not s or ":" not in s:
        return None
    h, m = s.split(":")[:2]
    return int(h) + int(m) / 60


def load_event_days(path):
    """{날짜: [공연 dict]} (event_days_2025.csv)"""
    out = defaultdict(list)
    for r in _read_csv(path):
        out[r["날짜"]].append({
            "name": r["공연명"],
            "venue": r["공연장명"],
            "is_kspo": KSPO_KEYWORD in r["공연장명"],
            "start": parse_hhmm(r["시작 시각"]),
            "start_src": r["시작 시각 출처"],
            "kopis_id": r["KOPIS 공연ID"],
        })
    return dict(out)


def load_kopis(path):
    """KOPIS 테이블 행 목록. '날짜별 회차 시작 시각'을 {날짜: [시각 float]} 로 풀어 '_sched' 에 둠."""
    rows = _read_csv(path)
    for r in rows:
        sched = defaultdict(list)
        for x in r["날짜별 회차 시작 시각"].split(";"):
            x = x.strip()
            if x:
                sched[x[:10]].append(parse_hhmm(x[11:]))
        r["_sched"] = {d: sorted(v) for d, v in sched.items()}
    return rows


def load_holidays_upcoming(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)["holidays"]
