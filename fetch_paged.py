"""
공공데이터포털 XML 오픈API를 페이지 단위로 받아 저장합니다. (fetch_api_to_csv.py 기반)

- 인증키는 .env 의 DATA_GO_KR_KEY(Decoding 키)에서 읽습니다. 키는 출력·로그·파일에 남기지 않습니다.
- 페이지마다 data/raw/<name>/page_00001.csv 로 저장하므로 중단돼도 이어 받습니다(이미 있는 페이지는 건너뜀).
- 호출 수는 data/raw/<name>/_calls.log 에 날짜별로 기록하고, --daily-budget 를 넘기면 멈춥니다.

사용 예:
  # 1) 구조 확인: 1페이지만 받아 totalCount, 컬럼, 샘플을 출력
  python fetch_paged.py --name parking --key-var KEY_PARKING --url "<EndPoint+상세기능>" --probe --rows 1000
  # 2) 전체 수집 후 하나로 합치기
  python fetch_paged.py --name parking --key-var KEY_PARKING --url "<EndPoint+상세기능>" --rows 1000 --daily-budget 900
  python fetch_paged.py --name parking --merge data/raw/parking_all.csv
"""
import argparse
import csv
import datetime as dt
import glob
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.abspath(__file__))
OK_CODES = (None, "00", "0", "000", "0000", "INFO-000")


def load_key(var):
    path = os.path.join(ROOT, ".env")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith(var + "="):
                    v = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if v:
                        return v
    v = os.environ.get(var)
    if not v:
        sys.exit(f".env 에 {var} 가 비어 있습니다.")
    return v


def redact(text, key):
    for k in (key, urllib.parse.quote(key, safe=""), urllib.parse.quote_plus(key)):
        text = text.replace(k, "***")
    return text


INTERVAL = 3          # 호출 사이 최소 간격(초). --interval 로 바꿈
MAX_ATTEMPTS = None   # 이번 실행 최대 시도 수. --max-attempts 로 바꿈
RUN = {"attempts": 0, "ok": 0}


class StopRun(Exception):
    pass


def fetch(url, params, key, outdir, timeout=300, retries=5):
    """모든 시도(실패 포함)를 _calls.log 와 stderr 에 남깁니다. 실패한 시도도 한도에 잡힐 수 있어 예산에 포함합니다.
    429(요청 과다)는 길게, 504(게이트웨이 시간 초과)는 짧게 쉬고 다시 시도합니다."""
    full = url + ("&" if "?" in url else "?") + urllib.parse.urlencode({"serviceKey": key, **params})
    last = None
    for attempt in range(retries):
        if MAX_ATTEMPTS is not None and RUN["attempts"] >= MAX_ATTEMPTS:
            raise StopRun()
        RUN["attempts"] += 1
        t0 = time.time()
        try:
            with urllib.request.urlopen(full, timeout=timeout) as resp:
                body = resp.read()
            log_call(outdir, params.get("pageNo"), "ok")
            RUN["ok"] += 1
            print(f"  시도 {attempt + 1}: 성공 {time.time() - t0:.1f}초, {len(body):,} bytes", file=sys.stderr)
            return body
        except Exception as e:
            last = e
            code = getattr(e, "code", None)
            log_call(outdir, params.get("pageNo"), f"fail {code or type(e).__name__}")
            if code and 400 <= code < 500 and code != 429:  # 인증·요청 오류는 재시도해도 같음
                raise RuntimeError(redact(f"요청 실패(재시도 안 함) params={params}: {e}", key))
            wait = max(INTERVAL, 30 * (attempt + 1) if code == 429 else 5 * (attempt + 1))
            print(redact(f"  시도 {attempt + 1}: 실패 {time.time() - t0:.1f}초 ({e}) → {wait}초 대기", key), file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError(redact(f"요청 실패 params={params}: {last}", key))


def parse(xml_bytes, key):
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        raise RuntimeError("XML 파싱 실패. 응답 앞부분: " + redact(xml_bytes[:500].decode("utf-8", "replace"), key))
    code = root.findtext(".//resultCode")
    msg = root.findtext(".//resultMsg") or root.findtext(".//returnAuthMsg")
    if code not in OK_CODES:
        raise RuntimeError(f"API 오류 resultCode={code} resultMsg={msg}")
    total = root.findtext(".//totalCount")
    meta = {t: root.findtext(f".//{t}") for t in ("resultCode", "resultMsg", "numOfRows", "pageNo", "totalCount")}
    items = [{c.tag: (c.text or "").strip() for c in item} for item in root.iter("item")]
    return items, (int(total) if total and total.isdigit() else None), meta


def calls_today(outdir):
    log = os.path.join(outdir, "_calls.log")
    today = dt.date.today().isoformat()
    if not os.path.exists(log):
        return 0
    with open(log, encoding="utf-8") as f:
        return sum(1 for line in f if line.startswith(today))


def log_call(outdir, page, status="ok"):
    with open(os.path.join(outdir, "_calls.log"), "a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now().isoformat(timespec='seconds')} page={page} {status}\n")


def write_csv(path, rows):
    cols = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def merge(outdir, out):
    rows = []
    for p in sorted(glob.glob(os.path.join(outdir, "page_*.csv"))):
        with open(p, encoding="utf-8-sig", newline="") as f:
            rows.extend(csv.DictReader(f))
    write_csv(out, rows)
    print(f"병합 완료: {out} ({len(rows)}행)", file=sys.stderr)


def main():
    for st in (sys.stdout, sys.stderr):
        st.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True, help="data/raw/<name>/ 에 저장")
    ap.add_argument("--url")
    ap.add_argument("--key-var", help=".env 의 키 변수명 (KEY_EVENTS / KEY_LINKED / KEY_PARKING)")
    ap.add_argument("--rows", type=int, default=1000)
    ap.add_argument("--param", action="append", default=[], help="추가 요청 변수 키=값")
    ap.add_argument("--probe", action="store_true", help="1페이지만 받아 구조 출력")
    ap.add_argument("--daily-budget", type=int, default=900, help="오늘 이 데이터셋에 쓸 최대 호출 수")
    ap.add_argument("--merge", metavar="OUT.csv", help="저장된 페이지를 하나로 합침")
    ap.add_argument("--expect-total", type=int, help="totalCount 대신 쓸 기대 건수 (totalCount 가 틀린 API 용)")
    ap.add_argument("--interval", type=float, default=3, help="호출 사이 최소 간격(초)")
    ap.add_argument("--max-attempts", type=int, help="이번 실행에서 시도(실패 포함)가 N회가 되면 멈춤")
    ap.add_argument("--stop-after", type=int, help="이번 실행에서 새로 받은 페이지가 N개가 되면 멈춤")
    ap.add_argument("--keep-title", help="TITLE 에 이 문자열이 든 행만 저장. 다른 행이 섞인 페이지를 만나면 그 페이지까지 저장하고 멈춤")
    a = ap.parse_args()
    global INTERVAL, MAX_ATTEMPTS
    INTERVAL, MAX_ATTEMPTS = a.interval, a.max_attempts

    outdir = os.path.join(ROOT, "data", "raw", a.name)
    os.makedirs(outdir, exist_ok=True)
    if a.merge:
        return merge(outdir, a.merge)
    if not a.url:
        sys.exit("--url 이 필요합니다.")
    if not a.key_var:
        sys.exit("--key-var 가 필요합니다.")
    key = load_key(a.key_var)
    extra = dict(p.split("=", 1) for p in a.param)

    if a.probe:
        raw = fetch(a.url, {"pageNo": 1, "numOfRows": a.rows, **extra}, key, outdir)
        with open(os.path.join(outdir, "probe_page1.xml" if a.rows == 1000 else f"probe_page1_rows{a.rows}.xml"), "wb") as f:
            f.write(raw)
        items, total, meta = parse(raw, key)
        cols = list(dict.fromkeys(k for r in items for k in r))
        print(json.dumps({"meta": meta, "items_on_page": len(items), "columns": cols,
                          "sample": items[:5]}, ensure_ascii=False, indent=2))
        if total:
            print(f"예상 페이지 수(numOfRows={a.rows}): {-(-total // a.rows)}", file=sys.stderr)
        return

    page, total, got, fetched = 1, a.expect_total, 0, 0
    while True:
        path = os.path.join(outdir, f"page_{page:05d}.csv")
        if os.path.exists(path):
            with open(path, encoding="utf-8-sig", newline="") as f:
                got += sum(1 for _ in csv.DictReader(f))
            page += 1
            continue
        if a.stop_after is not None and fetched >= a.stop_after:
            print(f"--stop-after {a.stop_after} 도달. 다음은 page {page}", file=sys.stderr)
            break
        if total is not None and got >= total:
            print(f"기대 건수 도달: {got}/{total}", file=sys.stderr)
            break
        if calls_today(outdir) >= a.daily_budget:
            print(f"오늘 호출 예산({a.daily_budget}) 도달. page {page} 부터 내일 다시 실행하세요.", file=sys.stderr)
            break
        try:
            items, t, _ = parse(fetch(a.url, {"pageNo": page, "numOfRows": a.rows, **extra}, key, outdir), key)
        except StopRun:
            print(f"--max-attempts {MAX_ATTEMPTS} 도달. 다음은 page {page}", file=sys.stderr)
            break
        total = total or t
        if not items:
            break
        other = 0
        if a.keep_title:
            kept = [r for r in items if a.keep_title in r.get("TITLE", "")]
            other = len(items) - len(kept)
            items = kept
        fetched += 1
        if items:
            write_csv(path, items)
        got += len(items)
        print(f"page {page}: {len(items)}행 저장, 누적 {got} (totalCount={total}, 제외 {other}행)", file=sys.stderr)
        if other:
            print(f"page {page} 에 TITLE 이 '{a.keep_title}' 아닌 행 {other}개 → 멈춤", file=sys.stderr)
            break
        page += 1
        time.sleep(INTERVAL)  # 호출 사이 최소 간격


if __name__ == "__main__":
    try:
        main()
    finally:
        if RUN["attempts"]:
            print(f"이번 실행: 시도 {RUN['attempts']}회, 성공 {RUN['ok']}회 "
                  f"(성공률 {RUN['ok'] / RUN['attempts']:.0%})", file=sys.stderr)
