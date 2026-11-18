"""엔진 v0 실행.

  python -m engine rules      # 기준선 → 특징 → 규칙 (output/rules_v0.json, output/features_2025.csv)
  python -m engine backtest   # 1~8월 학습 → 9~10월 평가 (output/backtest_v0.json)
  python -m engine forecast   # rules_v0.json 만 읽어 예보 (output/forecast.json)
  python -m engine report     # reports/engine_v0_report.md
  python -m engine all        # 위 네 단계를 차례로
"""
import csv
import json
import os
import sys

from .backtest import run_backtest
from .baseline import build_baseline
from .config import FORECAST_END, FORECAST_START, PATHS
from .data import full_days, load_event_days, load_hourly, load_kopis
from .features import extract_features
from .forecast import write_forecast
from .rules import derive_rules


def _dump(obj, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def _inputs():
    counts, holidays = load_hourly(PATHS["hourly"])
    return counts, holidays, full_days(counts), load_event_days(PATHS["event_days"])


def cmd_rules():
    counts, holidays, days, ev = _inputs()
    base = build_baseline(counts, days, set(ev), holidays)
    feats, skipped = extract_features(counts, days, base, ev, holidays)
    rules = derive_rules(feats, base, load_kopis(PATHS["kopis_2025"]), ev)
    rules["기준선"] = {t: {"날 수": b["n_days"], "날짜": b["days"],
                       "시간대별 주차대수 중앙값": b["level"], "시간대별 증감 중앙값": b["diff"]}
                   for t, b in base.items()}
    rules["입력 요약"] = {
        "② 날짜 수": len(counts), "하루 24행 모두 있는 날": len(days),
        "월별 24행 날 수": {m: sum(1 for d in days if d[5:7] == m) for m in sorted({d[5:7] for d in days})},
        "공연일(②) 수": len(ev), "24행 있는 공연일 수": sum(1 for d in days if d in ev),
        "특징에서 빠진 공연일": skipped,
    }
    _dump(rules, PATHS["rules"])
    with open(PATHS["features"], "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(feats[0].keys()))
        w.writeheader()
        w.writerows(feats)
    print(f"rules_v0.json: 학습 공연일 {len(feats)}일, 기준선 날 수 {rules['기준선 날 수']}, "
          f"유입 창 {rules['창']['유입']['상대 시각 범위']} ({rules['창']['유입']['적중률']:.0%}), "
          f"퇴장 창 {rules['창']['퇴장']['상대 시각 범위']} ({rules['창']['퇴장']['적중률']:.0%}), "
          f"등급 기준 {rules['확정 등급 기준']}")


def cmd_backtest():
    counts, holidays, days, ev = _inputs()
    res = run_backtest(counts, days, ev, holidays)
    _dump(res, PATHS["backtest"])
    v = res["v0"]
    print(f"backtest_v0.json: 평가 {res['평가 공연일 수']}일, 퇴장 {v['퇴장']['적중률']:.0%}, 유입 {v['유입']['적중률']:.0%}, "
          f"단순 기준선(20시) 퇴장 {res['단순 기준선']['퇴장(지시 예시 고정 시각)']['적중률']:.0%}")


def cmd_forecast():
    fc = write_forecast(PATHS["rules"], PATHS["upcoming"], PATHS["holidays_upcoming"], PATHS["forecast"],
                        FORECAST_START, FORECAST_END)
    print(f"forecast.json: {len(fc['예보'])}일")


def cmd_report():
    from .report import write_report
    write_report()
    print(f"보고서: {PATHS['report']}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    steps = {"rules": [cmd_rules], "backtest": [cmd_backtest], "forecast": [cmd_forecast], "report": [cmd_report],
             "all": [cmd_rules, cmd_backtest, cmd_forecast, cmd_report]}
    if cmd not in steps:
        sys.exit(__doc__)
    for step in steps[cmd]:
        step()


if __name__ == "__main__":
    main()
