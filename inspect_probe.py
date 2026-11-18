"""저장된 probe_page1.xml 을 다시 호출하지 않고 요약합니다.

사용: python inspect_probe.py data/raw/events/probe_page1.xml [--full-field 필드명 ...]
"""
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter

for st in (sys.stdout, sys.stderr):
    st.reconfigure(encoding="utf-8")

path = sys.argv[1]
root = ET.parse(path).getroot()
meta = {t: root.findtext(f".//{t}") for t in ("resultCode", "resultMsg", "numOfRows", "pageNo", "totalCount")}
items = [{c.tag: (c.text or "").strip() for c in it} for it in root.iter("item")]
cols = list(dict.fromkeys(k for r in items for k in r))
print("meta:", meta)
print("이 페이지 item 수:", len(items))
print("컬럼:", cols)
print("빈 값 수:", {c: sum(1 for r in items if not r.get(c)) for c in cols})


def short(v, n=160):
    v = re.sub(r"<[^>]+>", " ", v)
    v = re.sub(r"\s+", " ", v).strip()
    return v if len(v) <= n else v[:n] + "…"


print("\n샘플 5행 (HTML 태그 제거, 160자 자름):")
for r in items[:5]:
    print("-" * 60)
    for c in cols:
        print(f"  {c}: {short(r.get(c, ''))}")
