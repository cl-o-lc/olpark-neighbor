"""3. 규칙 도출. 숫자는 모두 특징 데이터에서 계산합니다.

- 유입·퇴장 집중 창: 상대 시각 분포의 최빈값 ± WINDOW_HALF_WIDTH. 창 안에 피크가 든 비율을 함께 저장.
- 혼잡 그룹: (KSPO 포함 여부, 공연 수 1 / 2개 이상). 그룹별 초과 주차대수 최대의 중앙값·사분위.
- 등급 후보 2가지(A: 그룹 중앙값 순위, B: 전체 공연일 삼분위 경계)를 계산합니다. 예보에는 config.GRADE_METHOD(B로 확정)를 씁니다.
  학습 스피어만이 높은 후보도 참고로 기록합니다.
- 예보 대상 판단용 (공연장, 장르) 표기율: 2025 KOPIS 회차 날짜 중 ②에 공연명이 붙은 날짜 비율.
"""
import math
import statistics
from collections import Counter

from .config import COVERAGE_MIN, GRADE_LABELS, GRADE_METHOD, WINDOW_HALF_WIDTH
from .stats import mode_int, quartiles, spearman


def group_key(has_kspo, n_perf):
    return f"{'KSPO' if has_kspo else 'noKSPO'}|{'1' if n_perf <= 1 else '2+'}"


def group_label(key):
    k, n = key.split("|")
    return f"{'KSPO DOME 포함' if k == 'KSPO' else 'KSPO DOME 없음'} · 공연 {'1개' if n == '1' else '2개 이상'}"


def window_from(rels):
    m = mode_int(rels)
    lo, hi = m - WINDOW_HALF_WIDTH, m + WINDOW_HALF_WIDTH
    hits = sum(1 for r in rels if lo <= r <= hi)
    return {
        "최빈 상대 시각": m,
        "상대 시각 범위": [lo, hi],
        "적중": hits,
        "공연일 수": len(rels),
        "적중률": hits / len(rels) if rels else None,
        "상대 시각 분포": {str(k): v for k, v in sorted(Counter(rels).items())},
    }


def in_window(rel, w):
    return w["상대 시각 범위"][0] <= rel <= w["상대 시각 범위"][1]


def group_stats(features, windows):
    groups = {}
    for f in features:
        groups.setdefault(group_key(f["KSPO 포함"], f["공연 수"]), []).append(f)
    out = {}
    for key in sorted(groups):
        fs = groups[key]
        q1, q2, q3 = quartiles([f["초과 주차대수 최대"] for f in fs])
        out[key] = {
            "이름": group_label(key),
            "공연일 수": len(fs),
            "초과 주차대수 중앙값": q2,
            "초과 주차대수 Q1": q1,
            "초과 주차대수 Q3": q3,
            "유입 창 적중": sum(1 for f in fs if in_window(f["초과 유입 상대 시각"], windows["유입"])),
            "퇴장 창 적중": sum(1 for f in fs if in_window(f["초과 유출 상대 시각"], windows["퇴장"])),
        }
    return out


def grade_candidates(features, groups):
    keys = sorted(groups, key=lambda k: (groups[k]["초과 주차대수 중앙값"], k))
    g = len(keys)
    # 후보 A: 그룹 중앙값 순위를 3단계에 고르게 배치 (가장 낮은 그룹=보통, 가장 높은 그룹=매우 높음)
    map_a = {}
    for i, k in enumerate(keys):
        idx = 1 if g == 1 else math.floor(i * (len(GRADE_LABELS) - 1) / (g - 1) + 0.5)
        map_a[k] = idx
    # 후보 B: 전체 공연일 초과 주차대수의 삼분위 경계에 그룹 중앙값이 어디 드는지
    xs = sorted(f["초과 주차대수 최대"] for f in features)
    c1, c2 = statistics.quantiles(xs, n=3, method="inclusive")
    map_b = {k: (0 if groups[k]["초과 주차대수 중앙값"] < c1 else 1 if groups[k]["초과 주차대수 중앙값"] < c2 else 2)
             for k in keys}
    cands = {
        "A": {"설명": "그룹 중앙값 순위를 3단계에 고르게 배치", "그룹별 등급": map_a},
        "B": {"설명": f"전체 공연일 초과 주차대수 삼분위 경계({c1:.0f}, {c2:.0f})에 그룹 중앙값을 대입",
              "경계": [c1, c2], "그룹별 등급": map_b},
    }
    for name, c in cands.items():
        c["학습 스피어만"] = evaluate_grades(features, c["그룹별 등급"])["스피어만"]
        c["그룹별 등급"] = {k: GRADE_LABELS[v] for k, v in c["그룹별 등급"].items()}
    best = max(cands, key=lambda n: (cands[n]["학습 스피어만"] or -9, n == "A"))
    return cands, best


def evaluate_grades(features, mapping):
    """mapping: {그룹 키: 등급 번호 또는 이름}. 그룹이 없는 날은 제외."""
    xs, ys = [], []
    for f in features:
        k = group_key(f["KSPO 포함"], f["공연 수"])
        if k in mapping:
            v = mapping[k]
            xs.append(GRADE_LABELS.index(v) if isinstance(v, str) else v)
            ys.append(f["초과 주차대수 최대"])
    return {"스피어만": spearman(xs, ys), "공연일 수": len(xs)}


def coverage(kopis_2025, event_days):
    """(공연장, 장르)별: 2025 KOPIS 회차 날짜 중 ②가 그 공연을 표기한 날짜 비율"""
    tagged = {(d, p["kopis_id"]) for d, ps in event_days.items() for p in ps if p["kopis_id"]}
    agg = {}
    for r in kopis_2025:
        key = f"{r['공연장명']}|{r['장르']}"
        a = agg.setdefault(key, {"회차 날짜 수": 0, "② 표기 날짜 수": 0})
        for d in r["_sched"]:
            if d.startswith("2025"):
                a["회차 날짜 수"] += 1
                a["② 표기 날짜 수"] += (d, r["공연ID"]) in tagged
    for a in agg.values():
        a["표기율"] = a["② 표기 날짜 수"] / a["회차 날짜 수"] if a["회차 날짜 수"] else 0
        a["예보 대상"] = a["표기율"] >= COVERAGE_MIN
    return dict(sorted(agg.items()))


def derive_rules(features, base, kopis_2025=None, event_days=None):
    windows = {
        "유입": window_from([f["초과 유입 상대 시각"] for f in features]),
        "퇴장": window_from([f["초과 유출 상대 시각"] for f in features]),
    }
    groups = group_stats(features, windows)
    cands, best = grade_candidates(features, groups)
    rules = {
        "버전": "v0",
        "학습 공연일 수": len(features),
        "학습 기간": [min(f["날짜"] for f in features), max(f["날짜"] for f in features)],
        "기준선 날 수": {t: b["n_days"] for t, b in base.items()},
        "창": windows,
        "그룹": groups,
        "등급 후보": cands,
        "학습 스피어만이 높은 후보": best,
        "확정 등급 기준": GRADE_METHOD,
        "설정": {"창 반폭(시간)": WINDOW_HALF_WIDTH, "예보 대상 최소 표기율": COVERAGE_MIN},
    }
    if kopis_2025 is not None:
        rules["예보 대상 공연장·장르"] = coverage(kopis_2025, event_days)
    return rules
