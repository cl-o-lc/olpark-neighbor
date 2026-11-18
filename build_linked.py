"""② 연계 데이터 원본(data/raw/linked/page_*.csv)을 파싱합니다. API 호출 없음.

출력
  data/interim/linked_hourly_2025.csv     : 일시, 주차대수, 기온, 풍향, 강수량, 습도, 휴일, 공연명, 공연관람객수
  data/agg/events_2025_from_linked.csv    : 날짜·공연명 단위로 묶은 2025 공연 목록
                                            (날짜, 공연명, 공연관람객수(그날 최대), 공연명이 붙은 시간대 목록, 휴일)

'방문객' 값은 주차대수의 3배(평일)·5배(주말·공휴일)로 계산된 값이라 어떤 산출물에도 넣지 않습니다.
DESCRIPTION 의 공연명에 쉼표가 들어갈 수 있어 '공연명:' 과 ',공연관람객수:' 사이를 통째로 자릅니다.
"""
import csv
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
DESC = re.compile(r"(?P<head>.*?)공연명:(?P<title>.*),\s*공연관람객수:(?P<aud>.*)$", re.S)


def parse_desc(d):
    m = DESC.match(d)
    if not m:
        return None
    out = {}
    for part in m["head"].split(","):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip()] = v.strip()
    out["공연명"] = m["title"].strip()
    out["공연관람객수"] = m["aud"].strip()
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    raw = []
    for p in sorted(glob.glob(os.path.join(ROOT, "data", "raw", "linked", "page_*.csv"))):
        with open(p, encoding="utf-8-sig", newline="") as f:
            raw += list(csv.DictReader(f))

    seen, rows, bad = set(), [], []
    for r in raw:
        if r["LOCAL_ID"] in seen:  # 고유 ID 로 중복 제거
            continue
        seen.add(r["LOCAL_ID"])
        d = parse_desc(r["DESCRIPTION"])
        if d is None:
            bad.append(r["LOCAL_ID"])
            continue
        rows.append({
            "일시": r["ISSUED_DATE"],
            "주차대수": d.get("주차대수", ""),
            "기온": d.get("기온", ""),
            "풍향": d.get("풍향", ""),
            "강수량": d.get("강수량", ""),
            "습도": d.get("습도", ""),
            "휴일": d.get("휴일", ""),
            "공연명": d["공연명"],
            "공연관람객수": d["공연관람객수"],
        })
    rows.sort(key=lambda x: x["일시"])

    os.makedirs(os.path.join(ROOT, "data", "interim"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "data", "agg"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "interim", "linked_hourly_2025.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    events = {}
    for r in rows:
        if not r["공연명"]:
            continue
        k = (r["일시"][:10], r["공연명"])
        e = events.setdefault(k, {"날짜": k[0], "공연명": k[1], "공연관람객수": 0, "시간대": [], "휴일": set()})
        try:
            e["공연관람객수"] = max(e["공연관람객수"], int(r["공연관람객수"] or 0))
        except ValueError:
            pass
        e["시간대"].append(r["일시"][11:16])
        if r["휴일"]:
            e["휴일"].add(r["휴일"])
    out = []
    for e in sorted(events.values(), key=lambda e: (e["날짜"], e["공연명"])):
        out.append({
            "날짜": e["날짜"],
            "공연명": e["공연명"],
            "공연관람객수": e["공연관람객수"],
            "공연명이 붙은 시간대": " ".join(sorted(e["시간대"])),
            "휴일": "; ".join(sorted(e["휴일"])),
        })
    with open(os.path.join(ROOT, "data", "agg", "events_2025_from_linked.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)

    print(f"원본 {len(raw)}행 → 고유 {len(seen)}행, 파싱 실패 {len(bad)}행 {bad[:5]}")
    print(f"linked_hourly_2025.csv: {len(rows)}행, {rows[0]['일시']} ~ {rows[-1]['일시']}")
    print(f"events_2025_from_linked.csv: {len(out)}행 (고유 공연명 {len({o['공연명'] for o in out})}개, 날짜 {len({o['날짜'] for o in out})}일)")


if __name__ == "__main__":
    main()
