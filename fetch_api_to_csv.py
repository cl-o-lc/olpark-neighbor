"""
공공데이터포털 오픈API(XML 응답)를 페이지 단위로 모두 받아 CSV 하나로 저장합니다.

사용 예:
  python fetch_api_to_csv.py \
    --url "https://apis.data.go.kr/.../getXXX" \
    --key "발급받은_일반_인증키(Decoding)" \
    --out linked_2025.csv

  # 요청 변수가 더 필요하면 --param 키=값 을 여러 번 붙입니다.
  python fetch_api_to_csv.py --url ... --key ... --out out.csv --param startDate=20250101

주의:
  - --url 에는 상세 페이지의 '요청주소(End Point) + 상세기능 경로'를 넣습니다.
  - --key 에는 마이페이지의 Decoding 키를 넣습니다. (스크립트가 URL 인코딩합니다)
  - 응답의 <item> 요소 아래 태그를 컬럼으로 펼칩니다. 페이지마다 컬럼이 달라도 합쳐서 저장합니다.
"""
import argparse
import csv
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


def fetch(url, params, timeout=60, retries=3):
    full = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    last_err = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(full, timeout=timeout) as resp:
                return resp.read()
        except Exception as e:  # 네트워크 오류는 잠시 쉬고 재시도
            last_err = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"요청 실패: {full}\n{last_err}")


def parse(xml_bytes):
    root = ET.fromstring(xml_bytes)
    code = root.findtext(".//resultCode")
    msg = root.findtext(".//resultMsg")
    if code not in (None, "00", "0", "000", "INFO-000"):
        raise RuntimeError(f"API 오류 resultCode={code} resultMsg={msg}")
    total = root.findtext(".//totalCount")
    items = []
    for item in root.iter("item"):
        row = {child.tag: (child.text or "").strip() for child in item}
        items.append(row)
    return items, int(total) if total and total.isdigit() else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--key", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--rows", type=int, default=1000, help="페이지당 건수(numOfRows)")
    ap.add_argument("--max-pages", type=int, default=100000)
    ap.add_argument("--param", action="append", default=[], help="추가 요청 변수 키=값")
    args = ap.parse_args()

    extra = dict(p.split("=", 1) for p in args.param)
    all_rows, columns = [], []
    page, total = 1, None

    while page <= args.max_pages:
        params = {"serviceKey": args.key, "pageNo": page, "numOfRows": args.rows, **extra}
        items, t = parse(fetch(args.url, params))
        if total is None:
            total = t
            print(f"totalCount = {total}", file=sys.stderr)
        if not items:
            break
        for r in items:
            for k in r:
                if k not in columns:
                    columns.append(k)
        all_rows.extend(items)
        print(f"page {page}: +{len(items)} (누적 {len(all_rows)})", file=sys.stderr)
        if total is not None and len(all_rows) >= total:
            break
        page += 1
        time.sleep(0.2)

    with open(args.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        w.writerows(all_rows)
    print(f"저장 완료: {args.out} ({len(all_rows)}행, 컬럼 {len(columns)}개)", file=sys.stderr)


if __name__ == "__main__":
    main()
