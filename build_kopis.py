"""KOPIS 원본(data/raw/kopis/list_*.json, detail_*.json)으로 올림픽공원 공연 테이블을 만듭니다. API 호출 없음.

출력
  data/agg/kopis_olpark_2025.csv      : 2025-01 ~ 2025-12 달별 목록에 나온 공연
  data/agg/kopis_olpark_upcoming.csv  : 2026-12 ~ 2027-03 달별 목록에 나온 공연
                                        (매일 갱신 워크플로는 engine/update.py 가 이 파일을 '오늘부터 60일'로 다시 씀)

dtguidance 풀이와 행 형식은 engine/kopis.py 를 씁니다.
공휴일: 2025 = ② 연계 데이터의 '휴일' 값, 예보 기간 = config/holidays_upcoming.json
"""
import csv
import datetime as dt
import json
import os
import sys

from engine.kopis import is_olpark, table_row

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(ROOT, "data", "raw", "kopis")


def holidays_2025():
    path = os.path.join(ROOT, "data", "interim", "linked_hourly_2025.csv")
    with open(path, encoding="utf-8-sig", newline="") as f:
        return {r["일시"][:10] for r in csv.DictReader(f) if r["휴일"].strip()}


def holidays_upcoming():
    with open(os.path.join(ROOT, "config", "holidays_upcoming.json"), encoding="utf-8") as f:
        return set(json.load(f)["holidays"])


def write_rows(rows, path):
    rows.sort(key=lambda r: (r["시작일"], r["공연ID"]))
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def build(periods, out_name, holidays, hol_note=""):
    ids = {}
    for st, ed in periods:
        with open(os.path.join(RAW, f"list_{st}_{ed}.json"), encoding="utf-8") as f:
            for r in json.load(f):
                ids.setdefault(r["mt20id"], r)
    rows = []
    for pid in sorted(ids):
        with open(os.path.join(RAW, f"detail_{pid}.json"), encoding="utf-8") as f:
            d = json.load(f)[0]
        if not is_olpark(d):  # 검색어 '올림픽'에 걸린 다른 시설(예: 한양대 올림픽체육관) 제외
            print(f"  제외: {pid} {d.get('prfnm', '')[:30]} | {d.get('fcltynm', '')}")
            continue
        rows.append(table_row(pid, d, holidays, hol_note))
    write_rows(rows, os.path.join(ROOT, "data", "agg", out_name))
    print(f"{out_name}: {len(rows)}행, 풀기 실패 {sum(r['dtguidance_parse_failed'] for r in rows)}행, "
          f"회차 합계 {sum(r['회차 수'] for r in rows)}")
    return rows


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    months_2025 = []
    for m in range(1, 13):
        last = (dt.date(2025 + m // 12, m % 12 + 1, 1) - dt.timedelta(days=1)).day
        months_2025.append((f"2025{m:02d}01", f"2025{m:02d}{last:02d}"))
    build(months_2025, "kopis_olpark_2025.csv", holidays_2025())
    upcoming = [("20261201", "20261231"), ("20270101", "20270131"), ("20270201", "20270228"), ("20270301", "20270331")]
    build(upcoming, "kopis_olpark_upcoming.csv", holidays_upcoming(),
          hol_note="HOL 회차: config/holidays_upcoming.json 의 공휴일 반영")


if __name__ == "__main__":
    main()
