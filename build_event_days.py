"""② 시간대 데이터(data/interim/linked_hourly_2025.csv)에서 공연-일 테이블을 만듭니다. API 호출 없음.

공연명 칸에 여러 공연이 ", " 또는 "\n, " 로 이어 붙은 경우가 있고, 공연명 안에도 쉼표가 있습니다.
그래서 쉼표로 자르지 않고 공연명 사전으로 분해합니다.

  1) 공연명 칸 값을 정리(줄마다 앞뒤 공백 제거 후 이어 붙이고, 연속 공백은 하나로)합니다.
  2) 짧은 값부터 보면서, 이미 사전에 있는 이름 2개 이상을 ", " 로 이어 정확히 만들 수 있는 값은 '복합'으로,
     그렇지 않은 값은 '단독 이름'으로 사전에 넣습니다.
  3) 복합 값은 사전 이름들로 분해합니다.
  4) 사전에 들어갔지만 복합으로 의심되는 값(원문에 줄바꿈이 있었거나, 앞/뒤 일부가 다른 사전 이름과 같은 값)은
     unresolved=1 로 표시합니다. 이 값은 분해하지 않고 문자열 그대로 공연명으로 둡니다.

출력: data/agg/event_days_2025.csv
  날짜, 공연명, 단독 관람객수, 해당 공연이 포함된 시간대 목록, 같은 날 겹친 다른 공연 수, 휴일, unresolved
  - 단독 관람객수: 그날 이 공연만 붙은 시간대의 공연관람객수 최대값(그런 시간대가 없으면 빈 값)
  - 같은 날 겹친 다른 공연 수: 그날 등장한 다른 공연(분해 후 기준) 수
"""
import csv
import os
import re
import sys
import unicodedata
from collections import defaultdict
from functools import lru_cache

ROOT = os.path.dirname(os.path.abspath(__file__))
SEP = re.compile(r"\s*,\s*")


def norm(s):
    s = "".join(line.strip() for line in s.splitlines())
    return re.sub(r"\s+", " ", s).strip()


def segment(value, names):
    """value 를 names 의 이름 2개 이상과 ', ' 구분자로 정확히 나눌 수 있으면 이름 목록, 아니면 None."""
    @lru_cache(None)
    def go(i):
        if i == len(value):
            return []
        for n in sorted(names, key=len, reverse=True):
            if value.startswith(n, i):
                j = i + len(n)
                if j == len(value):
                    return [n]
                m = SEP.match(value, j)
                if m and m.end() > j and "," in value[j:m.end()]:
                    rest = go(m.end())
                    if rest is not None:
                        return [n] + rest
        return None

    r = go(0)
    return r if r and len(r) >= 2 else None


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    with open(os.path.join(ROOT, "data", "interim", "linked_hourly_2025.csv"), encoding="utf-8-sig", newline="") as f:
        hourly = list(csv.DictReader(f))

    raw_vals = {}
    for r in hourly:
        if r["공연명"].strip():
            raw_vals.setdefault(norm(r["공연명"]), set()).add(r["공연명"])

    names, composite = set(), {}
    for v in sorted(raw_vals, key=len):
        seg = segment(v, frozenset(names))
        if seg:
            composite[v] = seg
        else:
            names.add(v)

    def suspicious(v):
        if any("\n" in raw for raw in raw_vals[v]):
            return True
        others = names - {v}
        return any(v.startswith(n + ",") or v.endswith(", " + n) or v.endswith("," + n) for n in others)

    unresolved = {v for v in names if suspicious(v)}

    # 의심 값은 아는 이름을 최대한 떼어 내고, 남은 조각만 unresolved 로 둡니다.
    #   (예: "A, B" 에서 A 만 사전에 있으면 → A + 미해결 "B")
    partial = {}
    base_names = names - unresolved
    for v in sorted(unresolved):
        bounds = [0] + [m.end() for m in SEP.finditer(v) if "," in m.group()] + [len(v)]
        starts = {b: k for k, b in enumerate(bounds)}

        def tail_end(i, nxt):  # i~nxt 조각에서 뒤쪽 구분자(쉼표·공백)를 뺀 끝 위치
            e = nxt
            while e > i and v[e - 1] in ", ":
                e -= 1
            return e

        @lru_cache(None)
        def best(i):  # (미해결 토큰 수, 조각 목록[(종류, 시작, 끝)])
            if i == len(v):
                return (0, [])
            cands = []
            for n in base_names:
                if v.startswith(n, i):
                    j = i + len(n)
                    nxt = len(v) if j == len(v) else next(
                        (b for b in bounds if b > j and SEP.fullmatch(v[j:b]) and "," in v[j:b]), None)
                    if nxt is not None:
                        c, ps = best(nxt)
                        cands.append((c, [("ok", i, j)] + ps))
            k = starts.get(i)
            if k is not None and k + 1 < len(bounds):
                nxt = bounds[k + 1]
                c, ps = best(nxt)
                cands.append((c + 1, [("unk", i, tail_end(i, nxt))] + ps))
            return min(cands, key=lambda x: (x[0], len(x[1]))) if cands else (99, [("unk", i, len(v))])

        cost, pieces = best(0)
        merged = []
        for kind, s, e in pieces:  # 붙어 있는 미해결 조각은 원문 구간 그대로 하나로 (공연명 안 쉼표 보존)
            if kind == "unk" and merged and merged[-1][0] == "unk":
                merged[-1] = ("unk", merged[-1][1], e)
            else:
                merged.append((kind, s, e))
        merged = [(k, v[s:e]) for k, s, e in merged]
        if any(k == "ok" for k, _ in merged):
            partial[v] = merged
    unresolved_pieces = {t for ps in partial.values() for k, t in ps if k == "unk"}
    unresolved = (unresolved - set(partial)) | unresolved_pieces

    def dict_parts(v):
        if v in partial:
            return [t for _, t in partial[v]]
        return composite.get(v, [v])

    # ---- KOPIS 2025 로 남은 unresolved 분해 + 모든 공연에 공연장·회차 시각 붙이기 ----
    K = load_kopis()
    dates_of = defaultdict(set)
    for r in hourly:
        if r["공연명"].strip():
            for p in dict_parts(norm(r["공연명"])):
                dates_of[p].add(r["일시"][:10])

    ksplit = {}
    with_comma = {p for p in dates_of if any("," in m.group() for m in SEP.finditer(p))}
    for u in sorted(unresolved | with_comma):
        pieces = kopis_split(u, dates_of[u], K, known=frozenset(names - {u}))
        n_ok = sum(1 for _, k in pieces if k) if pieces else 0
        n_known = sum(1 for t, k in pieces if k or t in names) if pieces else 0
        # unresolved 는 하나라도 맞으면 분해.
        # 사전 이름은 2조각 이상이고, 모든 조각이 KOPIS 공연이거나 ② 사전 이름이며, KOPIS 매칭이 1개 이상일 때만 분해.
        if (u in unresolved and n_ok >= 1) or (
                u not in unresolved and len(pieces) >= 2 and n_known == len(pieces) and n_ok >= 1):
            ksplit[u] = pieces
    still = {t for ps in ksplit.values() for t, k in ps if not k and t not in names}
    unresolved = (unresolved - set(ksplit)) | still

    def parts(v):
        out = []
        for p in dict_parts(v):
            out += [t for t, _ in ksplit[p]] if p in ksplit else [p]
        return out

    # 날짜별로 시간대·관람객 정리
    by_day = defaultdict(lambda: defaultdict(lambda: {"hours": [], "solo_aud": []}))
    holiday = {}
    for r in hourly:
        if not r["공연명"].strip():
            continue
        day, hh = r["일시"][:10], r["일시"][11:16]
        ps = parts(norm(r["공연명"]))
        holiday[day] = r["휴일"]
        for p in ps:
            by_day[day][p]["hours"].append(hh)
            if len(ps) == 1 and r["공연관람객수"].strip():
                by_day[day][p]["solo_aud"].append(int(r["공연관람객수"]))

    out = []
    for day in sorted(by_day):
        perfs = by_day[day]
        for p in sorted(perfs):
            d = perfs[p]
            hrs = sorted(d["hours"])
            k, why = kopis_match(p, {day}, K)
            ktimes = k["_sched"].get(day, []) if k else []
            hs = [int(h[:2]) for h in hrs]
            rule_like = hs == list(range(hs[0], hs[-1] + 1)) and len(hs) in (4, 5)
            if ktimes:
                st, src = ktimes[0], "KOPIS"
            elif rule_like:
                st, src = f"{hs[0] + 1:02d}:00", "②역산"
            else:
                st, src = "", "없음"
            out.append({
                "날짜": day,
                "공연명": p,
                "단독 관람객수": max(d["solo_aud"]) if d["solo_aud"] else "",
                "해당 공연이 포함된 시간대 목록": " ".join(hrs),
                "같은 날 겹친 다른 공연 수": len(perfs) - 1,
                "휴일": holiday.get(day, ""),
                "unresolved": 1 if p in unresolved else 0,
                "KOPIS 공연ID": k["공연ID"] if k else "",
                "KOPIS 공연명": k["공연명"] if k else "",
                "공연장ID": k["공연장ID(mt13id)"] if k else "",
                "공연장명": k["공연장명"] if k else "",
                "매칭 근거": why,
                "KOPIS 회차 시작 시각": " ".join(ktimes),
                "시작 시각": st,
                "시작 시각 출처": src,
            })

    os.makedirs(os.path.join(ROOT, "data", "agg"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "agg", "event_days_2025.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)

    aud = sorted(r["단독 관람객수"] for r in out if r["단독 관람객수"] != "")
    print(f"공연명 칸 고유 값 {len(raw_vals)}개 → 단독 이름 {len(names)}개, 복합 {len(composite)}개")
    print(f"KOPIS 로 분해한 unresolved 문자열 {len(ksplit)}개, 남은 unresolved {len(unresolved)}개")
    print(f"event_days_2025.csv: 공연-일 {len(out)}행, 고유 공연 {len({r['공연명'] for r in out})}개, "
          f"unresolved 행 {sum(r['unresolved'] for r in out)}")
    print(f"KOPIS 매칭 행 {sum(1 for r in out if r['KOPIS 공연ID'])}, 시작 시각 출처: "
          + str({s: sum(1 for r in out if r['시작 시각 출처'] == s) for s in ('KOPIS', '②역산', '없음')}))
    if aud:
        print(f"단독 관람객수: {len(aud)}행, 최소 {aud[0]}, 중앙값 {aud[len(aud) // 2]}, 최대 {aud[-1]}, 빈 값 {len(out) - len(aud)}행")
    print("KOPIS 분해:")
    for u, ps in ksplit.items():
        print("  ", u[:70], "→", [(t[:35], k["공연ID"] if k else None) for t, k in ps])
    print("남은 unresolved:")
    for v in sorted(unresolved):
        print("  ", v)


# ---------------- KOPIS 매칭 도구 ----------------
STOP = {"2025", "2024", "서울", "seoul", "in", "the", "concert", "tour", "콘서트", "live", "world"}


def knorm(s):
    """공백·괄호·구두점·대소문자(전각 포함) 정규화"""
    s = unicodedata.normalize("NFKC", s).lower()
    return re.sub(r"[\s\[\]<>〈〉《》()「」『』‘’'\"“”:\-–—·,.!?~/&]", "", s)


def ktokens(s):
    s = unicodedata.normalize("NFKC", s).lower()
    return {t for t in re.findall(r"[0-9a-z가-힣]+", s) if len(t) >= 2 and t not in STOP}


def load_kopis():
    with open(os.path.join(ROOT, "data", "agg", "kopis_olpark_2025.csv"), encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["_n"] = knorm(r["공연명"])
        r["_t"] = ktokens(r["공연명"])
        sched = defaultdict(list)
        for x in r["날짜별 회차 시작 시각"].split(";"):
            x = x.strip()
            if x:
                sched[x[:10]].append(x[11:])
        r["_sched"] = dict(sched)
    return rows


def kopis_match(name, dates, K):
    """(KOPIS 행 또는 None, 매칭 근거). 해당 날짜가 공연 기간 안인 KOPIS 공연만 후보."""
    n, nt = knorm(name), ktokens(name)
    best, why, score = None, "", 0
    for k in K:
        if not any(k["시작일"] <= d <= k["종료일"] for d in dates):
            continue
        kn = k["_n"]
        if n == kn:
            s, w = 3, "정규화 일치"
        elif min(len(n), len(kn)) >= 5 and kn in n and len(kn) / len(n) >= 0.6:
            s, w = 2 + len(kn) / max(len(n), 1), "포함(② 이름 ⊃ KOPIS 이름)"
        elif min(len(n), len(kn)) >= 5 and n in kn and len(n) / len(kn) >= 0.6:
            s, w = 2 + len(n) / max(len(kn), 1), "포함(KOPIS 이름 ⊃ ② 이름)"
        else:
            j = len(nt & k["_t"]) / max(1, len(nt | k["_t"]))
            if j < 0.5:
                continue
            s, w = 1 + j, f"토큰 유사도 {j:.2f}"
        if s > score:
            best, why, score = k, w, s
    if best:
        has = any(d in best["_sched"] for d in dates)
        why += "; 그날 KOPIS 회차 있음" if has else "; 공연 기간 안이지만 그날 KOPIS 회차 없음"
    return best, why


def kopis_split(u, dates, K, known=frozenset()):
    """unresolved 문자열을 쉼표 경계에서 나눠 각 조각을 KOPIS 공연과 매칭. [(조각, KOPIS 행 또는 None)]"""
    bounds = [0] + [m.end() for m in SEP.finditer(u) if "," in m.group()] + [len(u)]

    def tail(i, j):
        while j > i and u[j - 1] in ", ":
            j -= 1
        return j

    @lru_cache(None)
    def best(a):
        if a == len(bounds) - 1:
            return (0, ())
        cands = []
        for b in range(a + 1, len(bounds)):
            span = u[bounds[a]:tail(bounds[a], bounds[b])]
            k, _ = kopis_match(span, dates, K)
            c, rest = best(b)
            if k:
                cands.append((c, ((bounds[a], tail(bounds[a], bounds[b]), k["공연ID"]),) + rest))
            elif span in known:  # ② 사전에 단독으로 있는 이름도 확정 조각으로 인정
                cands.append((c, ((bounds[a], tail(bounds[a], bounds[b]), "KNOWN"),) + rest))
        c, rest = best(a + 1)
        cands.append((c + 1, ((bounds[a], tail(bounds[a], bounds[a + 1]), None),) + rest))
        # 미해결 조각 수가 적은 것 → 매칭된 조각이 많은 것 순
        return min(cands, key=lambda x: (x[0], -sum(1 for p in x[1] if p[2])))  # 미해결 적은 것 → 확정 조각 많은 것

    _, pieces = best(0)
    byid = {k["공연ID"]: k for k in K}
    merged = []
    for s, e, kid in pieces:
        if kid is None and merged and merged[-1][2] is None:
            merged[-1] = (merged[-1][0], e, None)
        else:
            merged.append((s, e, kid))
    return [(u[s:e], byid.get(kid) if kid else None) for s, e, kid in merged]

if __name__ == "__main__":
    main()
