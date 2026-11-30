# 올팍 이웃예보

**올림픽공원 공연일, 우리 동네 차량 예보.** 올림픽공원 인근 주민에게 공연일의 차량 유입·퇴장 집중 시간과 혼잡 등급을 알려 주는 정적 웹 서비스와 그 엔진입니다.

한국체육산업개발(주) 2026 공공데이터 활용 경진대회 출품작(개인)이며, 기관의 공식 서비스가 아닙니다.

## 데이터 출처

- **한국체육산업개발(주) 개방 데이터(문화 공공데이터광장)**: 「올림픽공원 차량입출차, 공연, 날씨정보 등 연계 데이터」, 「올림픽공원 입출차정보(전체구역)」, 올림픽공원 공연정보
- **공연예술통합전산망(KOPIS), 예술경영지원센터**: 공연목록·공연상세 오픈API.
  출처: (재)예술경영지원센터 공연예술통합전산망(www.kopis.or.kr)
  - KOPIS 오픈API 안내는 이 API로 만든 서비스에 출처를 반드시 밝히도록 정하고 있습니다. 화면 하단과 소개 페이지에 같은 문구를 넣었습니다.
  - 인증키는 1인당 1개이고 남에게 넘기거나 함께 쓸 수 없습니다. 이 저장소를 받아 쓰려면 각자 KOPIS에서 인증키를 받아야 합니다.
  - 인증키는 발급일부터 1년 동안 유효하고, 3개월 넘게 쓰지 않으면 승인이 취소됩니다.

## 준비

- Python 3.12 이상(워크플로는 3.14). 엔진·웹 생성은 표준 라이브러리만 씁니다(검증 그래프만 matplotlib).
- API 키는 `.env` 에만 둡니다 (`KEY_EVENTS`, `KEY_LINKED`, `KEY_PARKING`, `KEY_KOPIS`). `.env` 와 `data/raw/` 는 커밋하지 않습니다.

## 엔진 v0 실행

```bash
python -m engine all        # 아래 4단계를 차례로
python -m engine rules      # 기준선 → 특징 → 규칙: output/rules_v0.json, output/features_2025.csv
python -m engine backtest   # 1~8월 학습 → 9~10월 평가: output/backtest_v0.json
python -m engine forecast   # rules_v0.json 만 읽어 예보: output/forecast.json
python -m engine report     # reports/engine_v0_report.md (숫자는 output/*.json 에서 자동 채움)
```

Windows 콘솔에서 한글이 깨지면 `PYTHONIOENCODING=utf-8` 을 붙입니다. 같은 입력이면 같은 결과가 나옵니다.

### 입력

| 파일 | 내용 |
|---|---|
| `data/interim/linked_hourly_2025.csv` | ② 연계 데이터 시간대별 주차대수·휴일 (`build_linked.py`) |
| `data/agg/event_days_2025.csv` | 2025 공연-일: 공연장, 시작 시각 (`build_event_days.py`) |
| `data/agg/kopis_olpark_2025.csv` | KOPIS 2025 올림픽공원 공연 (예보 대상 공연장·장르 판단에 사용) |
| `data/agg/kopis_olpark_upcoming.csv` | KOPIS 다가오는 공연: 매일 갱신 때 오늘부터 60일 치로 다시 씀(`python -m engine.update`) |
| `config/holidays_upcoming.json` | 예보 기간 공휴일 (고정 공휴일만, 설 연휴는 확정 후 추가) |

### 엔진 구조 (`engine/`)

| 모듈 | 역할 |
|---|---|
| `config.py` | 경로와 지시·정책으로 정한 값(창 반폭, 백테스트 기간, 예보 대상 최소 표기율 등) |
| `data.py` | 입력 읽기, 날 유형(평일/휴무일) 판정 |
| `baseline.py` | 공연 없는 날로 날 유형·시간대별 주차대수 중앙값과 시간당 증감 중앙값 |
| `features.py` | 공연일 특징: 기준 시작 시각, 초과 주차대수, 초과 유입·유출 피크의 상대 시각 |
| `rules.py` | 유입·퇴장 집중 창, 혼잡 그룹 통계, 등급 후보 2가지, 예보 대상 공연장·장르 |
| `backtest.py` | 1~8월 학습 → 9~10월 평가, 단순 고정 시각 기준선과 비교 |
| `forecast.py` | `rules_v0.json` + 다가오는 공연 → 날짜별 예보 |
| `report.py` | 보고서 생성 |

### 용어

- **시간당 증감** diff(h) = 주차대수(h) − 주차대수(h−1): (h−1)시~h시 사이 순유입(+)·순유출(−).
- **상대 시각** = 피크 시각 h − 기준 시작 시각의 정시. 기준 시작 시각은 그날 KSPO DOME 공연 시작, 없으면 가장 이른 공연 시작.
- **집중 창**: 상대 시각 분포의 최빈값 ±1시간. 예보에는 흐름 구간(정시 단위)으로 씁니다.
- **피크 탐색 범위**: 유입·퇴장 피크는 기준 시작 정시 −6~+6시간 안에서만 찾습니다(`PEAK_SEARCH_REL`).
- **예보 표시**: 그룹의 2025 퇴장 창 적중률이 60% 미만이면 유입·퇴장 창을 넣지 않습니다(`DISPLAY_MIN_EXIT_HIT`).
  이때 등급은 그대로 두되, 가장 낮은 단계면 '영향 작음'으로 씁니다.
  사분위 범위는 `rules_v0.json`·보고서에만 두고, 예보에는 '비슷한 날 평소보다 늘어난 주차대수(중앙값)'만 넣습니다.
- 예보의 유입·퇴장 창은 정시 단위입니다(시작 시각을 정시로 내려 계산). 공연 목록의 시작 시각은 KOPIS 원래 값(예: 19:30)을 씁니다.
- 등급 기준은 후보 B(2025 공연일 초과 주차대수 삼분위 경계)로 확정했습니다(`GRADE_METHOD`). 가장 낮은 단계는 '영향 작음'으로 씁니다.

## 데이터 해석 주의

- **② 주차대수의 시각은 1시간 밀려 있습니다.** ③ 원자료 대조 결과, ② h시 행 − (h−1)시 행은 **h시~(h+1)시** 사이의 순유입(입차 − 출차)입니다
  (8월은 대수까지 거의 같음, `reports/parking_partial_check.md`). 즉 ② h시 행의 주차대수는 **(h+1)시 정각 무렵의 재차 대수**입니다.
  - 엔진은 이 해석으로 계산합니다(`engine/config.py` 의 `FLOW_OFFSET = 0`, `window_clock`).
  - **화면에 주차대수 자체를 시각과 함께 보여 줄 때는 ② h시 행을 '(h+1)시 기준'으로 표기해야 합니다.** 그대로 'h시'라고 쓰면 1시간 이르게 보입니다.
- ② 의 '방문객'은 주차대수의 3배(평일)·5배(주말·공휴일)로 계산된 값이라 쓰지 않습니다.
- ② 의 공연명이 붙은 시간대는 실측이 아니라 '공연 시작 1시간 전 ~ 3시간 후' 규칙으로 붙은 값입니다(KOPIS 시작 시각과 대조).
- ③ 은 받은 페이지 기준으로 8월만 하루 전체가 들어와 있고, 다른 달은 일부입니다. 다른 달끼리 대수를 비교하지 않습니다.

## ③ 입출차정보 수집 실행기 (Claude Code 와 무관하게 실행)

`run_parking.py` 는 끝날 때까지 스스로 이어 받습니다(60초 간격, 하루 시도 900회 상한, 연속 실패 시 5분 뒤 재시작, 상한 도달 시 다음 날 0시 1분부터).
같은 실행기가 두 개 뜨지 않도록 `data\raw\parking\run.lock` 으로 막습니다.

**시작** (PowerShell) — 콘솔 창 없이 `pythonw` 로 돌립니다. 콘솔 창의 '선택 모드'(창을 클릭하면 출력이 멈추는 기능)에
걸려 멈추는 일이 없고, 이 PowerShell 창을 닫아도 계속 돕니다. 화면에는 아무 창도 뜨지 않으니 진행은 아래 로그로 확인합니다.

```powershell
cd C:\Users\clo\olpark-event-forecast
Start-Process pythonw -ArgumentList run_parking.py -WorkingDirectory C:\Users\clo\olpark-event-forecast
```

`pythonw` 를 못 찾으면 전체 경로를 씁니다: `C:\Users\clo\AppData\Local\Programs\Python\Python314\pythonw.exe`.
PC 를 다시 켠 뒤에는 위 명령을 다시 실행합니다(받은 페이지 다음부터 이어 받음).

**다른 방법: Windows 작업 스케줄러** — 로그인할 때마다 창 없이 자동으로 시작하게 하려면 한 번 등록합니다.
재부팅이나 업데이트 재시작 뒤에도 다시 손대지 않고 이어 받습니다. 이미 돌고 있으면 잠금 파일 때문에 두 번째 실행기는 바로 끝나므로 중복되지 않습니다.
다 받은 뒤에는 등록을 지웁니다.

```powershell
# 등록 (로그인할 때 시작)
schtasks /Create /TN olpark-parking /SC ONLOGON /RL LIMITED /TR "C:\Users\clo\AppData\Local\Programs\Python\Python314\pythonw.exe C:\Users\clo\olpark-event-forecast\run_parking.py"
# 지금 바로 한 번 실행 / 상태 보기 / 등록 지우기
schtasks /Run /TN olpark-parking
schtasks /Query /TN olpark-parking
schtasks /Delete /TN olpark-parking /F
```

`run_parking.py` 는 파일 위치를 기준으로 경로를 잡으므로 작업 스케줄러에서 시작 위치를 따로 지정하지 않아도 됩니다.

**진행 확인**

```powershell
python parking_status.py                                   # 받은 페이지, 최근 성공률, 예상 완료일
python parking_status.py "2026-11-26 00:00"                # 특정 시각 기준
Get-Content data\raw\parking\run_auto.log -Tail 20 -Wait -Encoding UTF8   # 실행기 로그 실시간 보기
```

- `data\raw\parking\run_auto.log`: 실행기 로그(시작·재시작·대기·완료, 페이지별 결과)
- `data\raw\parking\_calls.log`: 모든 API 시도(성공·실패) 기록. 하루 상한 계산에 씀
- `data\raw\parking\page_00001.csv` …: 받은 페이지

**돌고 있는지 확인·멈추기·다시 시작**: 창이 없으므로 프로세스로 확인하고 멈춥니다. 다시 시작하면 받은 페이지 다음부터 이어 받습니다.
멈춘 직후 5분 안에는 잠금 신호가 남아 새 실행기가 바로 끝날 수 있으니, 그때는 `data\raw\parking\run.lock` 을 지우고 시작합니다.

```powershell
# 돌고 있는지 확인 (run_parking.py 와 fetch_paged.py 가 보이면 실행 중)
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" | Where-Object { $_.CommandLine -match 'run_parking|fetch_paged' } | Select-Object ProcessId, CommandLine
# 멈추기
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" | Where-Object { $_.CommandLine -match 'run_parking|fetch_paged' } | ForEach-Object { Stop-Process -Id $_.ProcessId }
```

**절전**: 실행기는 도는 동안 Windows 에 '유휴 절전 방지'를 요청합니다(끝나면 자동 해제). 덮개 닫기·전원 버튼·배터리 부족에 의한 절전은
막지 못하므로, 수집 기간에는 노트북 전원 설정에서 직접 바꿔 두세요.
- 설정 → 시스템 → 전원 및 배터리 → 화면, 절전 및 최대 절전 시간 제한 → '전원 연결 시 … 절전 모드로 전환' → **안 함**
- 제어판 → 하드웨어 및 소리 → 전원 옵션 → 덮개를 닫으면 수행할 작업 → 전원 연결 시 **아무 것도 안 함**

## 웹 (GitHub Pages) 과 매일 예보 갱신

- 화면: `web/` (정적 파일). `web/index.html`(예보), `web/about.html`(이 예보는 어떻게 만들었나요)은 `engine/web.py` 가 만듭니다.
  첫 화면은 '오늘 예보'(오늘이 예보일이 아니면 다음 예보일), 한눈에 보는 달력, 주 단위 날짜별 목록 순서입니다.
  시간 띠는 모든 날짜가 같은 가로축(기본 12시~다음 날 02시)을 쓰고, 위치는 `engine/web.py` 가 계산합니다.
  자바스크립트(`web/assets/app.js`)는 '오늘' 표시, '지금' 선, 지난 날 흐리게 하기(달력)·숨기기(목록),
  날짜가 바뀐 뒤 '오늘 예보' 다시 채우기, 갱신 지연 안내만 합니다. 꺼져 있어도 모든 날짜의 예보가 보입니다.
  외부 리소스는 Pretendard 웹폰트 CSS 하나뿐입니다(프레임워크·빌드 도구 없음).
- 아이콘과 공유 이미지: `web/assets/favicon.svg`, `apple-touch-icon.png`(180px), `og.png`(800×400).
  `og.png` 는 `tools/og/og.html` 을 헤드리스 브라우저의 800×400 창에서 한 번 캡처한 것입니다(매일 만들지 않음).
  바꾸면 `engine/web.py` 의 `og.png?v=1` 숫자를 올립니다.
- 데이터: `web/data/forecast.json`(예보), `web/data/status.json`(마지막 성공·시도 시각, 성공 여부), `web/data/about.json`(적중률 등).
- 매일 갱신: `.github/workflows/forecast.yml` 이 한국 시간 매일 00:17 에 `python -m engine.update` 를 실행합니다(GitHub 사정으로 몇 시간 늦게 돌 수 있음).
  KOPIS 오늘부터 60일 → `rules_v0.json` 으로 예보 → `web/` 생성 → 바뀐 파일 커밋 → Pages 배포.
  KOPIS 가 실패하면 기존 예보를 그대로 두고 `status.json` 에 실패만 기록합니다. 화면은 마지막 성공 시각을 보여 주고,
  3일 넘게 지나면 안내 문구를 띄웁니다.

**로컬에서 같은 순서로 확인**

```powershell
python -m engine.update             # KOPIS 조회(.env 의 KEY_KOPIS) → 예보 → web/ 생성
python -m engine.update --no-fetch  # KOPIS 호출 없이 기존 표로 예보·웹만 다시 만듦
python -c "from engine.web import build_site; build_site()"   # web/data/forecast.json 그대로 화면만 다시 만듦
start web\index.html
```

**공휴일**: `config/holidays_upcoming.json` 의 날짜만 공휴일로 봅니다(날 유형 표시와 KOPIS 'HOL' 회차에 씀).
60일 앞까지 예보하므로, 새 해의 공휴일·대체공휴일이 확정되면 이 파일에 추가하세요.

**예약 실행이 꺼졌을 때(60일 비활성 정책)**: 공개 저장소에서 60일 동안 활동이 없으면 GitHub 가 예약 실행을 끕니다.
화면에 '예보가 3일 넘게 갱신되지 않았어요'가 보이면 저장소 → **Actions** → 왼쪽 **매일 예보 갱신** →
위쪽 노란 안내의 **Enable workflow** 를 누른 뒤, **Run workflow** 로 한 번 수동 실행합니다.

## 데이터 수집·정리 스크립트

| 스크립트 | 내용 |
|---|---|
| `fetch_paged.py` | 문화공공데이터광장 API 페이지 단위 수집(이어 받기, 시도 로그, 하루 상한, 호출 간격) |
| `kopis_probe.py` | KOPIS 공연목록·상세 조회 |
| `run_parking.py` | ③ 전체 수집 실행기(60초 간격, 하루 시도 900회 상한, 실패 시 자동 재시작) |
| `parking_status.py` | ③ 수집 현황과 예상 완료일 (`python parking_status.py "2026-11-26 00:00"`) |
| `validate_parking_partial.py` | ③ 받은 페이지로 ② 시각 해석 확인·10분 단위 부분 검증 → `reports/parking_partial_check.md` |
| `august_10min_check.py` | 8월 ③ 전수 날짜로 KSPO DOME 공연일 10분 단위 그래프·표 → `reports/august_10min_check.md`, `reports/figures/` |
| `build_events.py`, `build_linked.py`, `build_event_days.py`, `build_kopis.py` | 원본 → `data/interim`, `data/agg` 정리 |

API 출처와 확인 기록은 `reports/api_sources.md` 에 있습니다.
