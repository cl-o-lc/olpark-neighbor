"""① 공연정보 원본(data/raw/events/page_*.csv)에서 공연 기간·시각을 파싱합니다. API 호출 없음.

출력
  data/interim/events_all_parsed.csv : 전체 2,502행 + 파싱 결과 (아무것도 버리지 않음)
  data/agg/events_2024_2025.csv      : 2024-07-01 ~ 2025-12-31 과 겹치는 공연
                                       (날짜를 못 읽은 행은 interim 파일에만 있음)

원본에는 공연 날짜 전용 필드가 없습니다. 날짜·시각은 temporalCoverage(대개 시각 문자열)와
description(HTML 본문)에서 정규식으로 뽑습니다. 연도가 안 적힌 날짜는 제목 등에 적힌 연도로 보충합니다.
"""
import csv
import datetime as dt
import glob
import html
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
RANGE = (dt.date(2024, 7, 1), dt.date(2025, 12, 31))
WD = r"\s*\(\s*[월화수목금토일]"  # 날짜 뒤 요일 괄호


def clean(s):
    s = html.unescape(s or "")
    s = re.sub(r"<[^>]+>", " ", s)
    s = s.replace("：", ":").replace("～", "~").replace("．", ".")
    return re.sub(r"\s+", " ", s).strip()


def find_dates(text, year_hint):
    """text 에서 (date, 근거) 목록. 연도 없는 날짜는 year_hint 로 채움(없으면 None)."""
    out = []
    taken = []

    def free(a, b):
        return all(b <= x or a >= y for x, y in taken)

    def add(m, y, mo, d, why):
        if not free(m.start(), m.end()):
            return
        try:
            out.append((m.start(), dt.date(y, mo, d) if y else (None, mo, d), why))
            taken.append((m.start(), m.end()))
        except ValueError:
            pass

    # 1) 2024년 10월 26일 / 2024. 10. 26 / 2024-10-26
    for m in re.finditer(r"(20\d\d)\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일", text):
        add(m, int(m[1]), int(m[2]), int(m[3]), "Y년M월D일")
    for m in re.finditer(r"(?<!\d)(20\d\d)\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})(?!\d)", text):
        add(m, int(m[1]), int(m[2]), int(m[3]), "Y.M.D")
    # 2) 10월 27일 (연도 없음)
    for m in re.finditer(r"(?<!\d)(\d{1,2})\s*월\s*(\d{1,2})\s*일", text):
        add(m, None, int(m[1]), int(m[2]), "M월D일")
    # 3) 9.21(토) / 10,5(토) / 7/26(월)
    for m in re.finditer(r"(?<![\d.])(\d{1,2})\s*[.,/]\s*(\d{1,2})(?=" + WD + ")", text):
        add(m, None, int(m[1]), int(m[2]), "M.D(요일)")
    # 4) 범위 뒤쪽 '- 27(일)' : 앞 날짜와 같은 달
    for m in re.finditer(r"[-~]\s*(\d{1,2})(?=" + WD + ")", text):
        if free(m.start(1), m.end(1)):
            out.append((m.start(1), (None, None, int(m[1])), "-D(요일)"))
            taken.append((m.start(1), m.end(1)))

    out.sort(key=lambda x: x[0])
    dates, last_y, last_m = [], None, None
    for _, v, why in out:
        if isinstance(v, dt.date):
            last_y, last_m = v.year, v.month
            dates.append(v)
            continue
        y, mo, d = v
        mo = mo or last_m
        y = y or last_y or year_hint
        if not (mo and y):
            continue
        if last_m and last_y and mo < last_m and y == last_y:  # 12월 → 1월 넘어감
            y += 1
        try:
            dates.append(dt.date(y, mo, d))
            last_y, last_m = y, mo
        except ValueError:
            pass
    return dates


def find_times(text):
    """원문에 나온 순서대로의 공연 시각 목록(HH:MM)과, 'HH:MM~HH:MM' 처럼 명시된 종료 시각.
    목록 첫 값 = 첫 회차 시작 시각."""
    found = []  # (위치, HH:MM)
    end = None
    for m in re.finditer(r"(?<!\d)([01]?\d|2[0-3])\s*:\s*([0-5]\d)(?!\d)", text):
        found.append((m.start(), f"{int(m[1]):02d}:{m[2]}"))
    for m in re.finditer(r"(오전|오후)\s*(\d{1,2})\s*시(?:\s*(\d{1,2})\s*분)?", text):
        h = int(m[2]) % 12 + (12 if m[1] == "오후" else 0)
        found.append((m.start(), f"{h:02d}:{int(m[3] or 0):02d}"))
    for m in re.finditer(r"(?<![\d:])(\d{1,2})\s*(PM|pm|AM|am)", text):
        h = int(m[1]) % 12 + (12 if m[2].lower() == "pm" else 0)
        found.append((m.start(), f"{h:02d}:00"))
    for m in re.finditer(r"(?<![\d:])(1\d|2[0-3])\s*시(?!간)", text):  # '18시'
        found.append((m.start(), f"{int(m[1]):02d}:00"))
    m = re.search(r"([01]?\d|2[0-3]):([0-5]\d)\s*[~\-]\s*([01]?\d|2[0-3]):([0-5]\d)", text)
    if m:
        end = f"{int(m[3]):02d}:{m[4]}"
    times = []
    for _, t in sorted(found):
        if t not in times and t != end:
            times.append(t)
    return times, end


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    rows = []
    for p in sorted(glob.glob(os.path.join(ROOT, "data", "raw", "events", "page_*.csv"))):
        with open(p, encoding="utf-8-sig", newline="") as f:
            rows += list(csv.DictReader(f))

    parsed = []
    for i, r in enumerate(rows):
        title, tc = r["title"].strip(), r["temporalCoverage"].strip()
        desc = clean(r["description"])
        tc_c = clean(tc)
        title_years = sorted({int(y) for y in re.findall(r"(?<!\d)(20[0-2]\d)(?!\d)", title)})
        all_years = sorted({int(y) for y in re.findall(r"(?<!\d)(20[0-2]\d)(?!\d)", " ".join([title, tc_c, desc]))})
        hint = title_years[-1] if title_years else (all_years[-1] if len(all_years) == 1 else None)

        dates, src = find_dates(tc_c, hint), "temporalCoverage"
        if not dates:
            dates, src = find_dates(desc[:2000], hint), "description"
        times, end_t = find_times(tc_c)
        if not times:
            times, end_t = find_times(desc[:2000])

        note = []
        if not dates:
            note.append("날짜 없음" if not re.search(r"\d{1,2}\s*[.,/월]\s*\d{1,2}", tc_c + " " + desc[:2000]) else "날짜 형식 미인식 또는 연도 불명")
        if title.startswith("주간행사"):
            note.append("주간행사계획(여러 행사 묶음)")
        parsed.append({
            "src_index": i,
            "공연명": title,
            "시작일": min(dates).isoformat() if dates else "",
            "종료일": max(dates).isoformat() if dates else "",
            "장소": r["spatial"].strip(),
            "원문 기간 문자열": tc,
            "시작 시각": times[0] if times else "",
            "종료 시각": end_t or "",
            "공연 시각 목록": " ".join(times),
            "parse_failed": 0 if dates else 1,
            "날짜 출처": src if dates else "",
            "언급 연도": " ".join(map(str, all_years)),
            "비고": "; ".join(note),
        })

    cols = list(parsed[0].keys())
    os.makedirs(os.path.join(ROOT, "data", "interim"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "data", "agg"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "interim", "events_all_parsed.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(parsed)

    def in_range(p):  # 날짜가 파싱된 행만. parse_failed 행은 interim 파일에만 둔다(2026-11-19 결정)
        if p["parse_failed"]:
            return False
        return p["시작일"] <= RANGE[1].isoformat() and p["종료일"] >= RANGE[0].isoformat()

    sel = [p for p in parsed if in_range(p)]
    sel.sort(key=lambda p: (p["parse_failed"], p["시작일"], p["공연명"]))
    with open(os.path.join(ROOT, "data", "agg", "events_2024_2025.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(sel)

    ok = [p for p in parsed if not p["parse_failed"]]
    print(f"전체 {len(parsed)}행, 날짜 파싱 성공 {len(ok)}, 실패 {len(parsed) - len(ok)}")
    print(f"events_2024_2025.csv: {len(sel)}행 (날짜 있음 {sum(1 for p in sel if not p['parse_failed'])}, parse_failed {sum(1 for p in sel if p['parse_failed'])})")


if __name__ == "__main__":
    main()
