"""웹 페이지 생성(GitHub Pages 용 정적 파일).

입력: web/data/forecast.json, web/data/status.json, output/rules_v0.json, output/backtest_v0.json
출력: web/index.html, web/about.html, web/data/about.json
- 화면 숫자(적중률 등)는 보고서(reports/engine_v0_report.md)와 같은 output/*.json 에서 읽습니다.
- 자바스크립트 없이도 내용은 다 보입니다. web/assets/app.js 는 '오늘' 표시, 지난 날짜 숨김, 갱신 지연 안내만 합니다.
"""
import datetime as dt
import html
import json
import os
import re

from .config import DISPLAY_MIN_EXIT_HIT, GRADE_LABELS, PATHS, ROOT, window_clock

WEB = os.path.join(ROOT, "web")
TITLE = "올팍 이웃예보"
SUBTITLE = "올림픽공원 공연일, 우리 동네 차량 예보"
DISCLAIMER = "한국체육산업개발(주) 2026 공공데이터 활용 경진대회 출품작(개인)이며, 기관의 공식 서비스가 아님"
STALE_DAYS = 3
WD = "월화수목금토일"
GRADE_CLASS = {"매우 높음": "g-vhigh", "높음": "g-high", "보통": "g-low", "영향 작음": "g-low",
               "해당 없음": "g-none", "근거 없음": "g-none"}
GRADE_HELP = {
    "매우 높음": "공연 때문에 주변 도로와 주차장이 매우 붐빌 수 있어요.",
    "높음": "공연 때문에 주변 도로와 주차장이 붐빌 수 있어요.",
    "영향 작음": "2025년 비슷한 날은 공연에 따른 차량 변화가 작았어요.",
    "해당 없음": "2025년 기록에서 주차 영향이 확인되지 않은 공연(아동극·연극 등)만 있는 날이에요.",
    "근거 없음": "2025년에 비슷한 날이 없어 예보하지 않았어요.",
}
E = html.escape


def _load(path, default=None):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def _kdate(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d.month}월 {d.day}일 ({WD[d.weekday()]})"


def _kdatetime(iso):
    if not iso:
        return "아직 없음"
    t = dt.datetime.fromisoformat(iso)
    return f"{t.year}년 {t.month}월 {t.day}일 {t.hour:02d}:{t.minute:02d}"


def _clock(s):
    """'21시~익일 00시' → '21시~다음 날 0시', '09시' → '9시'"""
    s = re.sub(r"익일 0?(\d+)시", r"다음 날 \1시", s)
    return re.sub(r"(?<![\d])0(\d)시", r"\1시", s)


def _hour(h):
    return f"{h}시" if h < 24 else f"다음 날 {h - 24}시"


def _page(title, body, updated_iso, status, active):
    stale_note = ("예보가 3일 넘게 갱신되지 않았어요. 공연 일정이 바뀌었을 수 있으니 공연장 공식 안내도 확인해 주세요.")
    fail_note = ""
    if status and status.get("성공") is False:
        fail_note = ('<p class="notice" role="status">최근 자동 갱신에 실패해 마지막으로 성공한 예보를 보여 드려요.</p>')
    nav = "".join(
        f'<a href="{href}"{" aria-current=\"page\"" if key == active else ""}>{label}</a>'
        for key, href, label in (("index", "index.html", "예보"), ("about", "about.html", "이 예보는 어떻게 만들었나요")))
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{SUBTITLE}. 올림픽공원 공연으로 주변에 차가 몰리는 시간을 미리 알려 드려요.">
<link rel="stylesheet" href="assets/style.css">
</head>
<body data-updated="{E(updated_iso or '')}" data-stale-days="{STALE_DAYS}">
<a class="skip" href="#main">본문으로 건너뛰기</a>
<header class="site">
  <p class="site-title"><a href="index.html">{TITLE}</a> <span class="site-sub">{SUBTITLE}</span></p>
  <nav aria-label="주 메뉴">{nav}</nav>
  <p class="updated">마지막 갱신 <time datetime="{E(updated_iso or '')}">{E(_kdatetime(updated_iso))}</time></p>
  <p class="notice" id="stale" role="status" hidden>{stale_note}</p>
  {fail_note}
</header>
<main id="main">
{body}
</main>
<footer class="site">
  <p class="disclaimer"><strong>{DISCLAIMER}</strong></p>
  <p>예보는 2025년 기록으로 만든 참고 정보예요. 실제 교통 상황과 다를 수 있어요.</p>
  <p>데이터 출처: 한국체육산업개발(주) 개방 데이터(문화 공공데이터광장)</p>
  <p>출처: (재)예술경영지원센터 공연예술통합전산망(<a href="https://www.kopis.or.kr">www.kopis.or.kr</a>)</p>
</footer>
<script src="assets/app.js" defer></script>
</body>
</html>
"""


def _perf_list(perfs):
    items = []
    for p in perfs:
        extra = "" if p.get("등급 계산 포함") else ' <span class="muted">(주차 영향 기록 없는 공연)</span>'
        items.append(f'<li><span class="perf-name">{E(p["공연명"])}</span>'
                     f'<span class="perf-meta">{E(p["공연장"])} · {E(p["시작 시각"])} 시작</span>{extra}</li>')
    return f'<ul class="perfs">{"".join(items)}</ul>'


def _badge(grade):
    return f'<span class="badge {GRADE_CLASS.get(grade, "g-none")}">{E(grade)}</span>'


def _day(e):
    date, grade = e["날짜"], e["등급"]
    head = (f'<span class="day-date">{E(_kdate(date))}</span> <span class="today-tag" hidden>오늘</span> {_badge(grade)}')
    if grade in ("해당 없음", "근거 없음"):
        return (f'<details class="day day-none" data-date="{date}"><summary>{head}'
                f'<span class="muted"> 공연 {len(e["공연 목록"])}개</span></summary>'
                f'<p class="help">{E(GRADE_HELP.get(grade, ""))}</p>{_perf_list(e["공연 목록"])}</details>')
    rows = []
    if "유입 집중 창" in e:
        rows.append(f'<div><dt>들어오는 차가 많은 시간</dt><dd>{E(_clock(e["유입 집중 창"]))}</dd></div>')
        rows.append(f'<div><dt>나가는 차가 많은 시간</dt><dd>{E(_clock(e["퇴장 집중 창"]))}</dd></div>')
        windows = f'<dl class="windows">{"".join(rows)}</dl>'
    elif grade == "영향 작음":
        windows = f'<p class="help">{E(GRADE_HELP["영향 작음"])}</p>'
    else:
        windows = '<p class="help">차가 늘 것으로 보이지만, 몰리는 시각은 일정하지 않았어요.</p>'
    why = [f'<p>{E(e.get("근거", ""))}</p>']
    if e.get("비슷한 날 평소보다 늘어난 주차대수(중앙값)"):
        why.append(f'<p>비슷한 날 평소보다 늘어난 주차대수(중앙값): <strong>{E(e["비슷한 날 평소보다 늘어난 주차대수(중앙값)"])}</strong></p>')
    if e.get("그룹"):
        why.append(f'<p class="muted">비슷한 날 기준: {E(e["그룹"])}</p>')
    return (f'<article class="day" data-date="{date}" aria-labelledby="h-{date}">'
            f'<h2 id="h-{date}">{head}</h2>'
            f'<p class="help">{E(GRADE_HELP.get(grade, ""))}</p>{windows}{_perf_list(e["공연 목록"])}'
            f'<details class="why"><summary>근거와 비슷한 날 보기</summary>{"".join(why)}</details></article>')


def _index(fc):
    days = fc.get("예보", []) if fc else []
    period = fc.get("생성 기준", {}).get("기간", ["", ""]) if fc else ["", ""]
    legend = "".join(f'<li>{_badge(g)} {E(GRADE_HELP[g])}</li>' for g in ("매우 높음", "높음", "영향 작음", "해당 없음"))
    lst = "\n".join(_day(e) for e in days) or '<p>예보할 공연이 없어요.</p>'
    return f"""<h1>{TITLE}</h1>
<p class="subtitle">{SUBTITLE}</p>
<p class="lead">올림픽공원(KSPO DOME, 올림픽홀 등) 공연 때문에 주변에 차가 몰리는 시간을 미리 알려 드려요.
시간은 1시간 단위예요.</p>
<p class="muted">예보 기간: {E(period[0])} ~ {E(period[1])}</p>
<p class="notice" id="today-info" hidden>오늘은 올림픽공원에 등록된 공연이 없어요.</p>
<details class="legend"><summary>등급 설명</summary><ul>{legend}</ul></details>
<section aria-label="날짜별 예보" class="days">
{lst}
</section>"""


def _about(rules, bt):
    w_in, w_out = rules["창"]["유입"], rules["창"]["퇴장"]
    i0, i1 = window_clock(19, w_in["상대 시각 범위"])
    o0, o1 = window_clock(19, w_out["상대 시각 범위"])
    gm = rules["등급 후보"][rules["확정 등급 기준"]]["그룹별 등급"]
    groups = sorted(rules["그룹"].items(), key=lambda kv: kv[1]["초과 주차대수 중앙값"])
    trs = []
    for k, g in groups:
        exit_rate = g["퇴장 창 적중"] / g["공연일 수"]
        shown = "영향 작음" if gm[k] == GRADE_LABELS[0] else gm[k]
        win = "표시" if exit_rate >= DISPLAY_MIN_EXIT_HIT and shown != "영향 작음" else "표시 안 함"
        trs.append(f"<tr><th scope=\"row\">{E(g['이름'])}</th><td>{g['공연일 수']}일</td>"
                   f"<td>약 {round(g['초과 주차대수 중앙값'] / 10) * 10:,}대</td>"
                   f"<td>{g['퇴장 창 적중']}/{g['공연일 수']} ({exit_rate:.0%})</td>"
                   f"<td>{g['유입 창 적중']}/{g['공연일 수']} ({g['유입 창 적중'] / g['공연일 수']:.0%})</td>"
                   f"<td>{_badge(shown)}</td><td>{win}</td></tr>")
    v, s = bt["v0"], bt["단순 기준선"]
    base_n = rules["기준선 날 수"]
    about = {"유입 적중률": w_in["적중률"], "퇴장 적중률": w_out["적중률"],
             "백테스트 퇴장": v["퇴장"]["적중률"], "백테스트 유입": v["유입"]["적중률"],
             "20시 고정 퇴장": s["퇴장(지시 예시 고정 시각)"]["적중률"], "기준선 날 수": base_n,
             "학습 공연일 수": rules["학습 공연일 수"]}
    with open(os.path.join(WEB, "data", "about.json"), "w", encoding="utf-8") as f:
        json.dump(about, f, ensure_ascii=False, indent=2)
    cuts = rules["등급 후보"][rules["확정 등급 기준"]].get("경계", [])
    return f"""<h1>이 예보는 어떻게 만들었나요</h1>

<h2>무엇을 알려 주나요</h2>
<p>올림픽공원 공연일에 주변 도로·주차장으로 <strong>들어오는 차가 많은 시간</strong>과 <strong>나가는 차가 많은 시간</strong>,
그리고 그날이 평소보다 얼마나 붐빌지(등급)를 알려 드려요.</p>

<h2>사용한 데이터</h2>
<p>한국체육산업개발(주) 개방 데이터(문화 공공데이터광장)와 공연예술통합전산망(KOPIS), 예술경영지원센터의 공연 일정을 썼어요.</p>
<ul>
  <li>한국체육산업개발(주) 「올림픽공원 차량입출차, 공연, 날씨정보 등 연계 데이터」(2025년, 시간대별 주차대수)
    — <a href="https://www.data.go.kr/data/15164822/openapi.do">공공데이터포털</a></li>
  <li>한국체육산업개발(주) 「올림픽공원 입출차정보(전체구역)」(2025년 일부 기간, 10분 단위 검증용)
    — <a href="https://www.data.go.kr/data/15159093/openapi.do">공공데이터포털</a></li>
  <li>(재)예술경영지원센터 공연예술통합전산망(KOPIS) 공연목록·공연상세 — 공연장, 공연 기간, 요일별 시작 시각
    (<a href="https://www.kopis.or.kr">www.kopis.or.kr</a>)</li>
</ul>

<h2>어떻게 계산하나요</h2>
<ol>
  <li>공연이 없는 2025년의 날(평일 {base_n.get('평일', 0)}일, 주말·공휴일 {base_n.get('휴무일', 0)}일)로 시간대별 '평소' 주차대수를 만들었어요.</li>
  <li>공연일 {rules['학습 공연일 수']}일마다 평소보다 차가 가장 많이 들어오고 나간 시각을 공연 시작 시각 기준으로 모았어요.</li>
  <li>가장 많이 나온 시각을 중심으로 앞뒤 1시간씩, 3시간 구간을 '많은 시간'으로 정했어요. 예를 들어 19시 시작이면
    들어오는 차는 {_hour(i0)}~{_hour(i1)}, 나가는 차는 {_hour(o0)}~{_hour(o1)}에 많아요.</li>
  <li>그날 KSPO DOME 공연이 있는지, 공연이 몇 개인지로 비슷한 날을 묶고, 평소보다 늘어난 주차대수의 중앙값으로 등급을 정했어요
    (경계 약 {round(cuts[0]) if cuts else '-'}대·{round(cuts[1]) if len(cuts) > 1 else '-'}대).</li>
  <li>앞으로의 공연 일정은 KOPIS에서 매일 새로 받아 와요.</li>
</ol>

<h2>2025년에 얼마나 맞았나요</h2>
<ul>
  <li>2025년 공연일 중 나가는 차가 가장 많았던 시각이 '나가는 차가 많은 시간' 안에 든 날: <strong>{w_out['적중률']:.0%}</strong>
    ({w_out['적중']}/{w_out['공연일 수']}일)</li>
  <li>들어오는 차가 가장 많았던 시각이 '들어오는 차가 많은 시간' 안에 든 날: <strong>{w_in['적중률']:.0%}</strong>
    ({w_in['적중']}/{w_in['공연일 수']}일)</li>
  <li>1~8월로 규칙을 만들고 9~10월에 시험했을 때: 나가는 차 {v['퇴장']['적중률']:.0%}, 들어오는 차 {v['유입']['적중률']:.0%}
    (비교: 모든 날 20시로 찍었을 때 나가는 차 {s['퇴장(지시 예시 고정 시각)']['적중률']:.0%})</li>
</ul>
<div class="table-wrap" tabindex="0" role="region" aria-label="비슷한 날 묶음별 2025년 기록 표(옆으로 넘겨 보기)"><table>
<caption>비슷한 날 묶음별 2025년 기록</caption>
<thead><tr><th scope="col">묶음</th><th scope="col">공연일</th><th scope="col">평소보다 늘어난 주차대수(중앙값)</th>
<th scope="col">나가는 시간 적중</th><th scope="col">들어오는 시간 적중</th><th scope="col">등급</th><th scope="col">시간 표시</th></tr></thead>
<tbody>{''.join(trs)}</tbody></table></div>

<h2>한계</h2>
<ul>
  <li>시간은 1시간 단위예요. 분 단위로 정확하지 않아요.</li>
  <li>주말·공휴일 중 공연이 없는 날이 2025년에 {base_n.get('휴무일', 0)}일뿐이라, 주말·공휴일의 '평소' 기준이 흔들릴 수 있어요.</li>
  <li>KSPO DOME 공연이 없는 날은 2025년에도 차가 몰리는 시각이 일정하지 않아 시각 예측이 어려워요. 그래서 이런 날은 시간을 표시하지 않아요.</li>
  <li>KOPIS에 등록되지 않았거나 바뀐 공연 일정은 반영되지 않아요.</li>
  <li>실시간 교통·주차 정보가 아니에요.</li>
</ul>"""


def build_site():
    fc = _load(os.path.join(WEB, "data", "forecast.json"), {})
    status = _load(os.path.join(WEB, "data", "status.json"), {})
    rules = _load(PATHS["rules"])
    bt = _load(PATHS["backtest"])
    updated = status.get("마지막 성공") or fc.get("생성 기준", {}).get("생성 시각")
    pages = {
        "index.html": (TITLE, _index(fc), "index"),
        "about.html": (f"이 예보는 어떻게 만들었나요 · {TITLE}", _about(rules, bt), "about"),
    }
    for name, (title, body, active) in pages.items():
        with open(os.path.join(WEB, name), "w", encoding="utf-8") as f:
            f.write(_page(title, body, updated, status, active))
