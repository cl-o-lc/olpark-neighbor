"""KOPIS 공연목록·공연상세 조회 (공연예술통합전산망 Open API).

- 인증키: .env 의 KEY_KOPIS. 출력·로그·파일에 남기지 않습니다.
- 공연목록은 한 번에 최대 31일·100건이라 달 단위로, 페이지를 넘기며 조회합니다.
- 서울(signgucode=11) + 공연시설명 검색어(shprfnmfct)로 좁혀 받고, 결과는 mt20id 로 합칩니다.
- 모든 시도를 data/raw/kopis/_calls.log 에 남깁니다. 호출 사이 1초 이상 쉽니다.

사용:
  python kopis_probe.py list 20261201 20261231
  python kopis_probe.py detail PF123456
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_paged import load_key, log_call, redact  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "data", "raw", "kopis")
BASES = ["https://www.kopis.or.kr/openApi/restful", "http://www.kopis.or.kr/openApi/restful"]
# 올림픽공원 공연장 검색어. KOPIS 시설명 표기를 몰라 넓게 잡고 결과의 fcltynm 으로 다시 분류합니다.
FACILITY_QUERIES = ["올림픽", "KSPO", "핸드볼", "티켓링크 라이브 아레나", "우리금융아트홀", "88잔디마당"]
_base = None


def get(path, params, key, tag):
    """https 를 먼저 시도하고 안 되면 문서에 적힌 http 로. 시도마다 로그."""
    global _base
    bases = [_base] if _base else BASES
    last = None
    for base in bases:
        for attempt in range(3):
            url = f"{base}/{path}?" + urllib.parse.urlencode({"service": key, **params})
            t0 = time.time()
            try:
                with urllib.request.urlopen(url, timeout=60) as r:
                    body = r.read()
                log_call(OUT, tag, f"ok {base.split(':')[0]}")
                _base = base
                time.sleep(1)
                return body
            except Exception as e:
                last = e
                code = getattr(e, "code", None)
                log_call(OUT, tag, f"fail {code or type(e).__name__} {base.split(':')[0]}")
                print(redact(f"  {tag} 시도 실패 {time.time() - t0:.1f}초: {e}", key), file=sys.stderr)
                if code and 400 <= code < 500 and code != 429:
                    break
                time.sleep(3 * (attempt + 1))
    raise RuntimeError(redact(f"KOPIS 요청 실패 {path} {params}: {last}", key))


def parse_dbs(body, key):
    root = ET.fromstring(body)
    rc = root.findtext(".//returncode") or root.findtext(".//returnCode")
    if rc and rc not in ("00",):
        msg = root.findtext(".//errmsg") or root.findtext(".//returnMsg") or ""
        if rc == "04":  # NODATA
            return []
        raise RuntimeError(f"KOPIS 오류 코드 {rc} {msg}")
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


def list_month(stdate, eddate, key, queries=None):
    found = {}
    for q in queries or FACILITY_QUERIES:
        page = 1
        while True:
            params = {"stdate": stdate, "eddate": eddate, "cpage": page, "rows": 100,
                      "signgucode": "11", "shprfnmfct": q}
            rows = parse_dbs(get("pblprfr", params, key, f"list {stdate} {q} p{page}"), key)
            for r in rows:
                e = found.setdefault(r["mt20id"], r)
                e.setdefault("_query", [])
                if q not in e["_query"]:
                    e["_query"].append(q)
            print(f"  {stdate}~{eddate} '{q}' p{page}: {len(rows)}건", file=sys.stderr)
            if len(rows) < 100:
                break
            page += 1
    return list(found.values())


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    os.makedirs(OUT, exist_ok=True)
    key = load_key("KEY_KOPIS")
    if sys.argv[1] == "list":
        st, ed = sys.argv[2], sys.argv[3]
        rows = list_month(st, ed, key, sys.argv[4].split("|") if len(sys.argv) > 4 else None)
        path = os.path.join(OUT, f"list_{st}_{ed}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=1)
        print(f"{st}~{ed}: 고유 공연 {len(rows)}건 → {path}")
    elif sys.argv[1] == "detail":
        pid = sys.argv[2]
        rows = parse_dbs(get(f"pblprfr/{pid}", {}, key, f"detail {pid}"), key)
        path = os.path.join(OUT, f"detail_{pid}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=1)
        print(json.dumps(rows, ensure_ascii=False, indent=1)[:3000])


if __name__ == "__main__":
    main()
