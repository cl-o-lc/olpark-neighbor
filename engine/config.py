"""엔진 v0 설정. 여기 있는 값은 데이터에서 계산한 결과가 아니라 지시·정책으로 정한 값입니다.
데이터에서 나오는 숫자(창, 적중률, 등급 경계 등)는 rules.py 가 계산해 output/rules_v0.json 에 씁니다."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PATHS = {
    "hourly": os.path.join(ROOT, "data", "interim", "linked_hourly_2025.csv"),
    "event_days": os.path.join(ROOT, "data", "agg", "event_days_2025.csv"),
    "kopis_2025": os.path.join(ROOT, "data", "agg", "kopis_olpark_2025.csv"),
    "upcoming": os.path.join(ROOT, "data", "agg", "kopis_olpark_upcoming.csv"),
    "holidays_upcoming": os.path.join(ROOT, "config", "holidays_upcoming.json"),
    "rules": os.path.join(ROOT, "output", "rules_v0.json"),
    "features": os.path.join(ROOT, "output", "features_2025.csv"),
    "backtest": os.path.join(ROOT, "output", "backtest_v0.json"),
    "forecast": os.path.join(ROOT, "output", "forecast.json"),
    "report": os.path.join(ROOT, "reports", "engine_v0_report.md"),
}

HOURS_PER_DAY = 24            # 하루 24행이 모두 있는 날만 사용
WINDOW_HALF_WIDTH = 1         # 집중 창 = 최빈 상대 시각 ±1시간 (지시)
KSPO_KEYWORD = "KSPO"         # 공연장명에 이 문자열이 있으면 KSPO DOME
BACKTEST_TRAIN_MONTHS = list(range(1, 9))    # 1~8월로 규칙 도출
BACKTEST_TEST_MONTHS = [9, 10]               # 9~10월에 적용
EXCLUDED_MONTHS_NOTE = [11, 12]              # 시간대 결측이 많아 백테스트에서 제외
SIMPLE_BASELINE_EXIT_HOUR = 20               # 단순 기준선: 모든 공연일 퇴장 시각을 20시로 (지시 예시)
# 비교용 지정 고정 시각: 이전(피크 탐색 범위를 좁히기 전) 학습 최빈 시각. 2026-11-19 지시로 비교에 포함.
SIMPLE_FIXED_SPECIFIED = {"퇴장": 21, "유입": 15}
# 예보 대상 공연: 2025년에 ②가 공연명을 붙인 비율이 이 값 이상인 (공연장, 장르) 조합만 등급 계산에 넣음.
# 정책값입니다(데이터에서 정한 값 아님). 보고서 '결정할 것'에 올림.
COVERAGE_MIN = 0.5
GRADE_LABELS = ["보통", "높음", "매우 높음"]
GRADE_METHOD = "B"   # 등급 기준 확정: 후보 B(2025 공연일 초과 주차대수 삼분위 경계) (2026-11-19 결정)
# 유입·퇴장 피크는 기준 시작 정시 −6시간 ~ +6시간 안에서만 찾음 (2026-11-19 결정)
PEAK_SEARCH_REL = (-6, 6)
# 예보 표시: 그룹의 퇴장 창 적중률(2025 전체 기준)이 이 값 미만이면 창을 넣지 않고 '영향 작음'으로 표시 (2026-11-19 결정)
DISPLAY_MIN_EXIT_HIT = 0.6
# 예보 기간: KOPIS 다가오는 공연을 조회한 기간(2026-12 ~ 2027-03)
FORECAST_START, FORECAST_END = "2026-12-01", "2027-03-31"

# ② 시간당 증감의 시각 해석 (2026-11-19 ③ 대조로 확정: 나)
#   diff(h) = 주차대수(h행) − 주차대수(h−1행) 는 h시~(h+1)시 사이의 순유입이다.
#   (8월 ③ 원자료의 시간별 '입차 − 출차'와 거의 정확히 같음. reports/engine_v0_report.md 참고)
#   FLOW_OFFSET = 흐름 구간 시작 시각 − 행 시각 h.  나) 0, 가) −1
FLOW_OFFSET = 0


def window_clock(s, rel_range, offset=None):
    """기준 시작 정시 s 와 상대 시각 범위 [lo, hi] → 흐름 구간 (시작 시, 끝 시). 끝은 그 시각 정각까지."""
    off = FLOW_OFFSET if offset is None else offset
    lo, hi = rel_range
    return s + lo + off, s + hi + 1 + off
