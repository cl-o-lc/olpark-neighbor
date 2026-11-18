"""③ 수집 현황: 받은 페이지 수, 최근 속도, 지금 속도로 끝나는 예상 날짜.

사용: python parking_status.py [기준시각, 예: "2026-11-26 00:00"]
"""
import datetime as dt
import glob
import os
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "data", "raw", "parking")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    asof = dt.datetime.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else dt.datetime.now()
    total = int(ET.parse(os.path.join(OUT, "probe_page1_rows10000.xml")).getroot().findtext(".//totalCount"))
    need = -(-total // 10000)
    pages = sorted(glob.glob(os.path.join(OUT, "page_*.csv")))
    calls = []
    with open(os.path.join(OUT, "_calls.log"), encoding="utf-8") as f:
        for line in f:
            ts = dt.datetime.fromisoformat(line.split()[0])
            if ts <= asof:
                calls.append((ts, " ok" in line or line.rstrip().endswith("ok") or line.split()[-1] == "ok"))
    ok_times = sorted(ts for ts, ok in calls if ok)
    done = sum(1 for p in pages if dt.datetime.fromtimestamp(os.path.getmtime(p)) <= asof)
    print(f"기준 시각: {asof.isoformat(timespec='minutes')}")
    print(f"받은 페이지: {done}/{need} ({done / need:.1%}), totalCount {total:,}")
    for days in (1, 3):
        since = asof - dt.timedelta(days=days)
        att = [c for c in calls if c[0] > since]
        oks = sum(1 for _, ok in att if ok)
        print(f"최근 {days}일: 시도 {len(att)}회, 성공 {oks}회 ({oks / len(att):.0%})" if att else f"최근 {days}일: 시도 없음")
    since = asof - dt.timedelta(days=3)
    recent_ok = [t for t in ok_times if t > since]
    if len(recent_ok) >= 2:
        span_days = max((asof - recent_ok[0]).total_seconds() / 86400, 1 / 24)
        rate = len(recent_ok) / span_days
        remain = need - done
        eta = asof + dt.timedelta(days=remain / rate) if rate > 0 else None
        print(f"최근 속도: 하루 약 {rate:.1f}페이지 → 남은 {remain}페이지, 예상 완료 {eta:%Y-%m-%d} 경"
              if eta else "속도 계산 불가")
    else:
        print("최근 성공이 적어 속도를 계산할 수 없음")


if __name__ == "__main__":
    main()
