"""KOPIS(공연예술통합전산망) 조회와 공연 회차 풀이. 로컬 스크립트와 매일 갱신 워크플로가 함께 씁니다.

- 인증키는 호출하는 쪽이 넘깁니다(로컬: .env 의 KEY_KOPIS, 워크플로: 저장소 Secret KEY_KOPIS).
- 키는 URL 에만 넣고, 오류 메시지·로그에는 가린 값만 남깁니다.
- 공연목록은 한 번에 최대 31일·100건이라 31일 이하 구간으로 나눠 페이지를 넘기며 받습니다.
- 출처 표기(이용 조건): (재)예술경영지원센터 공연예술통합전산망(www.kopis.or.kr)
"""
import datetime as dt
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

BASE = "https://www.kopis.or.kr/openApi/restful"
WDN = ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일"]
FACILITY_QUERY = "올림픽"          # 공연시설명 검색어. 결과는 fcltynm 이 '올림픽공원'으로 시작하는 것만 씀
OLPARK_PREFIX = "올림픽공원"
USER_AGENT = "olpark-neighbor/1.0"


class KopisError(RuntimeError):
    pass


def _redact(text, key):
    for k in (key, urllib.parse.quote(key, safe=""), urllib.parse.quote_plus(key)):
        if k:
            text = text.replace(k, "***")
    return text


def _get(path, params, key, retries=4, pause=1.0):
    url = f"{BASE}/{path}?" + urllib.parse.urlencode({"service": key, **params})
    # KOPIS 는 파이썬 기본 User-Agent(Python-urllib/…)를 'Request Blocked'(HTTP 400)로 막음(2026-11-26 확인). 서비스 이름으로 보냄.
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
            time.sleep(pause)
            return body
        except Exception as e:  # 네트워크·HTTP 오류
            last = e
            # 인증 오류(401/403)만 바로 멈춤. KOPIS 는 400 을 일시적으로 돌려주기도 해서(2026-11-19 확인) 다시 시도함.
            if getattr(e, "code", None) in (401, 403):
                break
            time.sleep(3 * (attempt + 1))
    raise KopisError(_redact(f"KOPIS 요청 실패 {path}: {last}", key))


def _parse(body, key):
    root = ET.fromstring(body)
    rc = root.findtext(".//returncode") or root.findtext(".//returnCode")
    if rc and rc != "00":
        if rc == "04":  # NODATA
            return []
        msg = root.findtext(".//errmsg") or root.findtext(".//returnMsg") or ""
        raise KopisError(_redact(f"KOPIS 오류 코드 {rc} {msg}", key))
    out = []
    for db in root.iter("db"):
        row = {}
        for c in db:
            if len(c):
                row[c.tag] = [(g.tag, (g.text or "").strip()) for g in c.iter() if g is not c and (g.text or "").strip()]
            else:
                row[c.tag] = (c.text or "").strip()
        out.append(row)
    return out


def periods(start, end, max_days=31):
    """[start, end] 를 31일 이하 구간으로 나눔. date → [(YYYYMMDD, YYYYMMDD)]"""
    out, cur = [], start
    while cur <= end:
        stop = min(end, cur + dt.timedelta(days=max_days - 1))
        out.append((cur.strftime("%Y%m%d"), stop.strftime("%Y%m%d")))
        cur = stop + dt.timedelta(days=1)
    return out


def list_performances(stdate, eddate, key, query=FACILITY_QUERY):
    """서울(signgucode=11) + 공연시설명 검색어로 공연목록. {mt20id: 목록 행}"""
    found, page = {}, 1
    while True:
        params = {"stdate": stdate, "eddate": eddate, "cpage": page, "rows": 100,
                  "signgucode": "11", "shprfnmfct": query}
        rows = _parse(_get("pblprfr", params, key), key)
        for r in rows:
            found.setdefault(r["mt20id"], r)
        if len(rows) < 100:
            return found
        page += 1


def performance_detail(pid, key):
    rows = _parse(_get(f"pblprfr/{pid}", {}, key), key)
    if not rows:
        raise KopisError(f"KOPIS 상세 없음 {pid}")
    return rows[0]


# ---------------- 회차 풀이 ----------------
def parse_guidance(g):
    """dtguidance → ({요일번호 또는 'HOL': [HH:MM, ...]}, 풀지 못한 조각 목록)"""
    rules, bad = {}, []
    for m in re.finditer(r"([^(),]+?)\s*\(([^)]*)\)", g):
        days, times = m.group(1).strip(), [t.strip() for t in m.group(2).split(",") if t.strip()]
        if not all(re.fullmatch(r"\d{1,2}:\d{2}", t) for t in times):
            bad.append(m.group(0))
            continue
        times = [f"{int(t.split(':')[0]):02d}:{t.split(':')[1]}" for t in times]
        if days == "HOL":
            keys = ["HOL"]
        elif days == "매일":
            keys = list(range(7))
        else:
            rng = re.fullmatch(r"(\S+요일)\s*~\s*(\S+요일)", days)
            if rng and rng[1] in WDN and rng[2] in WDN:
                keys = list(range(WDN.index(rng[1]), WDN.index(rng[2]) + 1))
            elif days in WDN:
                keys = [WDN.index(days)]
            else:
                bad.append(m.group(0))
                continue
        for k in keys:
            rules.setdefault(k, [])
            rules[k] += [t for t in times if t not in rules[k]]
    leftover = re.sub(r"([^(),]+?)\s*\(([^)]*)\)", "", g).replace(",", "").strip()
    if leftover:
        bad.append(leftover)
    return rules, bad


def expand(d, holidays):
    """공연 기간 × dtguidance → ['YYYY-MM-DD HH:MM', ...], 실패 여부, 풀지 못한 조각, HOL 포함 여부"""
    g = d.get("dtguidance", "") or ""
    rules, bad = parse_guidance(g)
    start = dt.date(*map(int, d["prfpdfrom"].split(".")))
    end = dt.date(*map(int, d["prfpdto"].split(".")))
    out = []
    day = start
    while day <= end:
        iso = day.isoformat()
        times = rules.get("HOL") if (iso in holidays and "HOL" in rules) else rules.get(day.weekday())
        for t in times or []:
            out.append(f"{iso} {t}")
        day += dt.timedelta(days=1)
    failed = bool(bad) or not rules or not out
    return out, failed, bad, "HOL" in rules


def is_olpark(d):
    return d.get("fcltynm", "").startswith(OLPARK_PREFIX)


def table_row(pid, d, holidays, hol_note=""):
    """상세 → kopis_olpark_*.csv 한 행"""
    sched, failed, bad, has_hol = expand(d, holidays)
    venue = re.sub(r"^올림픽공원\s*\((.*)\)$", r"\1", d.get("fcltynm", "")).strip()
    note = []
    if bad:
        note.append("풀지 못한 조각: " + " | ".join(bad))
    if has_hol and hol_note:
        note.append(hol_note)
    return {
        "공연ID": pid,
        "공연명": d.get("prfnm", ""),
        "공연장ID(mt13id)": d.get("mt13id", ""),
        "공연장명": venue,
        "시작일": d["prfpdfrom"].replace(".", "-"),
        "종료일": d["prfpdto"].replace(".", "-"),
        "dtguidance 원문": d.get("dtguidance", ""),
        "날짜별 회차 시작 시각": "; ".join(sched),
        "회차 수": len(sched),
        "dtguidance_parse_failed": 1 if failed else 0,
        "장르": d.get("genrenm", ""),
        "비고": "; ".join(note),
    }
