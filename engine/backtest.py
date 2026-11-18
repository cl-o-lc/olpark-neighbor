"""4. 백테스트: 1~8월로 기준선·규칙을 만들고 9~10월 공연일에 적용합니다. 11~12월은 제외합니다."""
from collections import Counter

from .baseline import build_baseline
from .config import (BACKTEST_TEST_MONTHS, BACKTEST_TRAIN_MONTHS, EXCLUDED_MONTHS_NOTE,
                     SIMPLE_BASELINE_EXIT_HOUR, SIMPLE_FIXED_SPECIFIED, WINDOW_HALF_WIDTH)
from .features import extract_features
from .rules import derive_rules, evaluate_grades, group_key, group_label, in_window
from .stats import mode_int


def _rate(hits, n):
    return {"적중": hits, "공연일 수": n, "적중률": hits / n if n else None}


def run_backtest(counts, days, event_days, holidays):
    month = lambda d: int(d[5:7])  # noqa: E731
    train_days = [d for d in days if month(d) in BACKTEST_TRAIN_MONTHS]
    test_days = [d for d in days if month(d) in BACKTEST_TEST_MONTHS]
    base = build_baseline(counts, train_days, set(event_days), holidays)
    train_f, _ = extract_features(counts, train_days, base, event_days, holidays)
    test_f, test_skipped = extract_features(counts, test_days, base, event_days, holidays)
    rules = derive_rules(train_f, base)
    w_in, w_out = rules["창"]["유입"], rules["창"]["퇴장"]

    res = {
        "학습 월": BACKTEST_TRAIN_MONTHS,
        "평가 월": BACKTEST_TEST_MONTHS,
        "제외 월": EXCLUDED_MONTHS_NOTE,
        "제외 이유": "11~12월은 하루 24행이 모두 있는 날이 적고(각 7일) 시간대 결측이 많음",
        "학습 공연일 수": len(train_f),
        "평가 공연일 수": len(test_f),
        "평가에서 빠진 공연일(기준선·시작 시각 없음)": test_skipped,
        "학습 기준선 날 수": {t: b["n_days"] for t, b in base.items()},
        "학습 규칙": {"유입 창": w_in["상대 시각 범위"], "퇴장 창": w_out["상대 시각 범위"],
                  "유입 창 학습 적중률": w_in["적중률"], "퇴장 창 학습 적중률": w_out["적중률"]},
        "v0": {
            "퇴장": _rate(sum(1 for f in test_f if in_window(f["초과 유출 상대 시각"], w_out)), len(test_f)),
            "유입": _rate(sum(1 for f in test_f if in_window(f["초과 유입 상대 시각"], w_in)), len(test_f)),
        },
        "등급 순위상관(평가)": {
            name: evaluate_grades(test_f, c["그룹별 등급"]) for name, c in rules["등급 후보"].items()
        },
        "학습 스피어만이 높은 후보(1~8월)": rules["학습 스피어만이 높은 후보"],
    }

    # 단순 기준선: 모든 공연일에 같은 고정 시각(±창 반폭)을 예측
    def fixed(hour, key):
        hits = sum(1 for f in test_f if abs(f[key] - hour) <= WINDOW_HALF_WIDTH)
        return {"고정 시각": hour, **_rate(hits, len(test_f))}

    exit_mode = mode_int([f["초과 유출 최소 시각"] for f in train_f])
    in_mode = mode_int([f["초과 유입 최대 시각"] for f in train_f])
    res["단순 기준선"] = {
        "퇴장(지시 예시 고정 시각)": fixed(SIMPLE_BASELINE_EXIT_HOUR, "초과 유출 최소 시각"),
        "퇴장(학습 최빈 시각)": fixed(exit_mode, "초과 유출 최소 시각"),
        "유입(학습 최빈 시각)": fixed(in_mode, "초과 유입 최대 시각"),
        "퇴장(지정 고정 시각)": fixed(SIMPLE_FIXED_SPECIFIED["퇴장"], "초과 유출 최소 시각"),
        "유입(지정 고정 시각)": fixed(SIMPLE_FIXED_SPECIFIED["유입"], "초과 유입 최대 시각"),
    }
    by_type = {}
    for t in sorted({f["날 유형"] for f in test_f}):
        fs = [f for f in test_f if f["날 유형"] == t]
        by_type[t] = {
            "퇴장": _rate(sum(1 for f in fs if in_window(f["초과 유출 상대 시각"], w_out)), len(fs)),
            "유입": _rate(sum(1 for f in fs if in_window(f["초과 유입 상대 시각"], w_in)), len(fs)),
        }
    res["v0 날 유형별"] = by_type

    def by_group(fs):
        out = {}
        for k in sorted({group_key(f["KSPO 포함"], f["공연 수"]) for f in fs}):
            g = [f for f in fs if group_key(f["KSPO 포함"], f["공연 수"]) == k]
            out[k] = {"이름": group_label(k),
                      "퇴장": _rate(sum(1 for f in g if in_window(f["초과 유출 상대 시각"], w_out)), len(g)),
                      "유입": _rate(sum(1 for f in g if in_window(f["초과 유입 상대 시각"], w_in)), len(g))}
        return out

    res["그룹별 적중(백테스트 학습 1~8월, 학습 창 기준)"] = by_group(train_f)
    res["그룹별 적중(백테스트 평가 9~10월)"] = by_group(test_f)
    res["평가 공연일 상세"] = [
        {k: f[k] for k in ("날짜", "날 유형", "공연 수", "KSPO 포함", "기준 시작 시각", "초과 주차대수 최대",
                           "초과 유입 최대 시각", "초과 유입 상대 시각", "초과 유출 최소 시각", "초과 유출 상대 시각")}
        for f in test_f
    ]
    res["평가 퇴장 피크 시각 분포"] = dict(sorted(Counter(f["초과 유출 최소 시각"] for f in test_f).items()))
    return res
