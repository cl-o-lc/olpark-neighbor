"""웹 페이지 생성(GitHub Pages 용 정적 파일).

입력: web/data/forecast.json, web/data/status.json, output/rules_v0.json, output/backtest_v0.json
출력: web/index.html, web/about.html, web/data/about.json
- 화면 숫자(적중률 등)는 보고서(reports/engine_v0_report.md)와 같은 output/*.json 에서 읽습니다.
- 자바스크립트 없이도 모든 날짜의 예보가 보입니다. web/assets/app.js 는 오늘 표시, '지금' 선,
  지난 날 흐리게 하기, 날짜가 바뀐 뒤 '오늘 예보' 영역 다시 채우기, 갱신 지연 안내만 합니다.
- 시간 띠의 위치(left/width %)는 여기서 계산합니다. 모든 날짜가 같은 가로축을 씁니다.
"""
import datetime as dt
import html
import json
import math
import os
import re

from .config import DISPLAY_MIN_EXIT_HIT, GRADE_LABELS, PATHS, ROOT, window_clock

WEB = os.path.join(ROOT, "web")
TITLE = "올팍 이웃예보"
SUBTITLE = "올림픽공원 공연일, 우리 동네 차량 예보"
INTRO = "올림픽공원 공연 때문에 주변에 차가 몰리는 시간을 1시간 단위로 미리 알려 드려요."
DISCLAIMER = "한국체육산업개발(주) 2026 공공데이터 활용 경진대회 출품작(개인)이며, 기관의 공식 서비스가 아님"
SITE_URL = "https://cl-o-lc.github.io/olpark-neighbor/"
FONT_CSS = "https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css"
STALE_DAYS = 3
AXIS_DEFAULT = (12, 26)   # 시간 띠 기본 범위: 12시 ~ 다음 날 02시
WD = "월화수목금토일"
GRADE_CLASS = {"매우 높음": "g-vhigh", "높음": "g-high", "보통": "g-low", "영향 작음": "g-low",
               "해당 없음": "g-none", "근거 없음": "g-none"}
CAL_CLASS = {"매우 높음": "c-vhigh", "높음": "c-high", "보통": "c-low", "영향 작음": "c-low",
             "해당 없음": "c-none", "근거 없음": "c-none"}
FORECAST_GRADES = ("매우 높음", "높음", "보통", "영향 작음")   # '오늘 예보' 영역에 올리는 등급
GRADE_HELP = {
    "매우 높음": "공연 때문에 주변 도로와 주차장이 매우 붐빌 수 있어요.",
    "높음": "공연 때문에 주변 도로와 주차장이 붐빌 수 있어요.",
    "영향 작음": "2025년 비슷한 날은 공연에 따른 차량 변화가 작았어요.",
    "해당 없음": "주차 영향 기록이 없는 공연(아동극·연극 등)만 있는 날이에요.",
    "근거 없음": "2025년에 비슷한 날이 없어 예보하지 않았어요.",
}
NOTE_NONE_TODAY = "오늘은 주차 영향 기록이 없는 공연만 있어요."
NO_TIME = "몰리는 시각이 일정하지 않아 시간은 표시하지 않아요."
E = html.escape


def _load(path, default=None):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def _kdate(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d.month}월 {d.day}일 ({WD[d.weekday()]})"


def _kdate_long(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d.month}월 {d.day}일 {WD[d.weekday()]}요일"


def _md(d):
    return f"{d.month}월 {d.day}일"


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


def _win_hours(s):
    """'21시~익일 00시' → (21, 24). 축 위의 시(다음 날은 24 이상)."""
    out = [int(h) + (24 if nxt else 0) for nxt, h in re.findall(r"(익일 )?(\d+)시", s or "")]
    return (out[0], out[1]) if len(out) == 2 else None


def _hm(s):
    """'19:30' → 19.5"""
    h, m = s.split(":")
    return int(h) + int(m) / 60


def _short_venue(v):
    """'KSPO DOME(체조경기장)' → 'KSPO DOME'"""
    return re.sub(r"\s*\(.*\)$", "", v).strip()


def _ref(e):
    """기준 공연(등급 계산의 기준이 된 공연) 행. 유입 창이 있으면 그 창과 맞는 회차를 고름."""
    cands = [p for p in e.get("공연 목록", []) if p["공연명"] == e.get("기준 공연")]
    if not cands:
        return None
    win = _win_hours(e.get("유입 집중 창"))
    if win:
        for p in cands:
            if int(_hm(p["시작 시각"])) == win[1]:
                return p
    return sorted(cands, key=lambda p: p["시작 시각"])[0]


def _axis(days):
    """모든 날짜가 함께 쓰는 가로축 (시작 시, 끝 시). 기본 범위를 넘으면 2시간 단위로 넓힘."""
    lo, hi = AXIS_DEFAULT
    for e in days:
        for k in ("유입 집중 창", "퇴장 집중 창"):
            w = _win_hours(e.get(k))
            if w:
                lo = min(lo, math.floor(w[0] / 2) * 2)
                hi = max(hi, math.ceil(w[1] / 2) * 2)
    return lo, hi


def _pct(x):
    return f"{x:.2f}".rstrip("0").rstrip(".")


def _band(e, axis):
    """시간 띠. 시각을 표시하는 날만 그림. 그 밖에는 안내 문장."""
    w_in, w_out = _win_hours(e.get("유입 집중 창")), _win_hours(e.get("퇴장 집중 창"))
    if not (w_in and w_out):
        if e["등급"] in ("영향 작음", "보통"):
            return f'<p class="no-time">{E(GRADE_HELP["영향 작음"])}</p>'
        return f'<p class="no-time">{NO_TIME}</p>'
    lo, hi = axis
    span = hi - lo

    def pos(h):
        return (h - lo) / span * 100

    ticks = "".join(f'<i class="tick" style="left:{_pct(pos(h))}%"></i>' for h in range(lo + 2, hi, 2))
    nums = "".join(f'<span style="left:{_pct(pos(h))}%">{h % 24:02d}</span>' for h in range(lo, hi + 1, 2))
    segs = "".join(
        f'<span class="seg seg-{cls}" style="left:{_pct(pos(w[0]))}%;width:{_pct(pos(w[1]) - pos(w[0]))}%"><b>{label}</b></span>'
        for cls, w, label in (("in", w_in, "들어옴"), ("out", w_out, "나감")))
    ref, top, mark = _ref(e), "", ""
    label = (f"들어오는 차가 많은 시간 {_hour(w_in[0])}부터 {_hour(w_in[1])}까지, "
             f"나가는 차가 많은 시간 {_hour(w_out[0])}부터 {_hour(w_out[1])}까지")
    if ref:
        x = pos(_hm(ref["시작 시각"]))
        if 0 <= x <= 100:
            top = f'<span class="show-label" style="left:{_pct(x)}%">공연 {E(ref["시작 시각"])}</span>'
            mark = f'<i class="mark-show" style="left:{_pct(x)}%"></i>'
        label += f", 공연 시작 {ref['시작 시각']}"
    return (f'<div class="band {GRADE_CLASS.get(e["등급"], "g-none").replace("g-", "b-")}" role="img" aria-label="{E(label)}" '
            f'data-axis-start="{lo}" data-axis-end="{hi}">'
            f'<div class="band-top">{top}</div>'
            f'<div class="band-track">{ticks}{segs}{mark}</div>'
            f'<div class="band-axis">{nums}</div></div>')


def _times(e):
    if "유입 집중 창" not in e:
        return ""
    return ('<dl class="times">'
            f'<div><dt>들어오는 차가 많은 시간</dt><dd>{E(_clock(e["유입 집중 창"]))}</dd></div>'
            f'<div><dt>나가는 차가 많은 시간</dt><dd>{E(_clock(e["퇴장 집중 창"]))}</dd></div></dl>')


def _conf_lines(e, groups):
    """신뢰도 문장 [(비율, 문장)]. 시간 줄과 같은 순서(들어오는 차, 나가는 차). 시각을 표시하는 날만."""
    g = groups.get(e.get("그룹"))
    if not g or "유입 집중 창" not in e:
        return []
    n = g["공연일 수"]
    return [(g["유입 창 적중"] / n, f"2025년 비슷한 날 {n}일 중 {g['유입 창 적중']}일은 들어오는 차가 이 시간에 가장 많았어요."),
            (g["퇴장 창 적중"] / n, f"2025년 비슷한 날 {n}일 중 {g['퇴장 창 적중']}일은 나가는 차가 이 시간에 가장 많았어요.")]


def _conf(e, groups):
    lines = _conf_lines(e, groups)
    if not lines:
        return ""
    return '<ul class="conf">' + "".join(
        f'<li><span class="meter" aria-hidden="true"><i style="width:{_pct(r * 100)}%"></i></span><span>{E(t)}</span></li>'
        for r, t in lines) + "</ul>"


def _badge(grade):
    return f'<span class="badge {GRADE_CLASS.get(grade, "g-none")}">{E(grade)}</span>'


def _timetable(perfs):
    rows = "".join(
        f'<li><time>{E(p["시작 시각"])}</time><span class="venue">{E(_short_venue(p["공연장"]))}</span>'
        f'<span class="name" title="{E(p["공연명"])}">{E(p["공연명"])}</span></li>'
        for p in sorted(perfs, key=lambda p: p["시작 시각"]))
    return f'<ul class="timetable">{rows}</ul>'


def _ref_line(e):
    ref = _ref(e)
    return f'{_short_venue(ref["공연장"])} · {ref["시작 시각"]} 시작' if ref else ""


def _data_attrs(e, groups):
    """'오늘 예보' 영역을 자바스크립트가 다시 채울 때 쓰는 값."""
    a = {"date": e["날짜"], "grade": e["등급"]}
    w_in, w_out = _win_hours(e.get("유입 집중 창")), _win_hours(e.get("퇴장 집중 창"))
    if w_in and w_out:
        a.update({"in-start": w_in[0], "in-end": w_in[1], "out-start": w_out[0], "out-end": w_out[1]})
    ref = _ref(e)
    if ref:
        a.update({"ref-start": ref["시작 시각"], "ref-venue": _short_venue(ref["공연장"])})
    lines = _conf_lines(e, groups)
    if lines:
        a.update({"conf": lines[0][1], "conf-rate": _pct(lines[0][0] * 100),
                  "conf2": lines[1][1], "conf2-rate": _pct(lines[1][0] * 100)})
    return " ".join(f'data-{k}="{E(str(v))}"' for k, v in a.items())


def _day(e, axis, groups):
    date, grade = e["날짜"], e["등급"]
    perfs = e["공연 목록"]
    if grade in ("해당 없음", "근거 없음"):
        what = "주차 영향 기록이 없는 공연만" if grade == "해당 없음" else "비슷한 날 기록 없음"
        return (f'<details class="day day-none" id="d-{date}" {_data_attrs(e, groups)}><summary>'
                f'<span class="day-date">{E(_kdate(date))}</span> <span class="today-tag" hidden>오늘</span>'
                f'<span class="none-what">{what}</span>'
                f'<span class="none-n">공연 {len(perfs)}개</span></summary>'
                f'<p class="help">{E(GRADE_HELP.get(grade, ""))}</p>{_timetable(perfs)}</details>')
    main = [p for p in perfs if p.get("등급 계산 포함")]
    rest = [p for p in perfs if not p.get("등급 계산 포함")]
    others = (f'<details class="others"><summary>그 밖의 공연 {len(rest)}개</summary>'
              f'<p class="help">주차 영향 기록이 없어 등급 계산에 넣지 않은 공연이에요.</p>'
              f'{_timetable(rest)}</details>') if rest else ""
    why = []
    if e.get("그룹"):
        why.append(f'<p>비슷한 날 기준: <strong>{E(e["그룹"])}</strong></p>')
    if e.get("비슷한 날 평소보다 늘어난 주차대수(중앙값)"):
        why.append(f'<p>비슷한 날에 평소보다 늘어난 주차 차량(중앙값): <strong>{E(e["비슷한 날 평소보다 늘어난 주차대수(중앙값)"])}</strong></p>')
    why.append('<p class="muted">비슷한 날은 2025년 기록 가운데 KSPO DOME 공연이 있는지, 공연이 1개인지 2개 이상인지가 같은 날이에요.</p>')
    return (f'<article class="day day-card" id="d-{date}" {_data_attrs(e, groups)} aria-labelledby="h-{date}">'
            f'<h4 id="h-{date}"><span class="day-date">{E(_kdate(date))}</span> '
            f'<span class="today-tag" hidden>오늘</span> {_badge(grade)}</h4>'
            f'<div class="band-slot">{_band(e, axis)}</div>{_times(e)}'
            f'{_timetable(main)}{others}{_conf(e, groups)}'
            f'<details class="why"><summary>근거와 비슷한 날 보기</summary>{"".join(why)}</details></article>')


def _week_start(d):
    return d - dt.timedelta(days=(d.weekday() + 1) % 7)   # 일요일


def _days_list(days, axis, groups):
    if not days:
        return "<p>예보할 공연이 없어요.</p>"
    out, cur = [], None
    for e in days:
        ws = _week_start(dt.date.fromisoformat(e["날짜"]))
        if ws != cur:
            if cur is not None:
                out.append("</section>")
            cur = ws
            we = ws + dt.timedelta(days=6)
            out.append(f'<section class="week" aria-label="{_md(ws)}부터 {_md(we)}까지"><div class="week-head"><h3>{_md(ws)} ~ {_md(we)}</h3><a class="to-cal" href="#cal-h">달력으로</a></div>')
        out.append(_day(e, axis, groups))
    out.append("</section>")
    return "\n".join(out)


def _calendar(days, period):
    """예보 기간 전체를 주 단위 7열(일~토)로. 등급은 색과 모양을 함께 씀."""
    if not (period and period[0] and period[1]):
        return ""
    start, end = dt.date.fromisoformat(period[0]), dt.date.fromisoformat(period[1])
    by = {e["날짜"]: e for e in days}
    cells = [f'<span class="cal-h" aria-hidden="true">{w}</span>' for w in "일월화수목금토"]
    d, last, first = _week_start(start), _week_start(end) + dt.timedelta(days=6), True
    while d <= last:
        iso = d.isoformat()
        if d < start or d > end:
            cells.append('<span class="cal-cell out"></span>')
        else:
            mo = f'<span class="mo">{d.month}월</span>' if (first or d.day == 1) else ""
            first = False
            e = by.get(iso)
            if e:
                g = e["등급"]
                cells.append(f'<a class="cal-cell {CAL_CLASS.get(g, "c-none")}" href="#d-{iso}" data-cal="{iso}" '
                             f'aria-label="{_kdate_long(iso)}, {E(g)}">{mo}<span class="n">{d.day}</span>'
                             f'<i class="mk" aria-hidden="true"></i></a>')
            else:
                cells.append(f'<span class="cal-cell c-empty" data-cal="{iso}">{mo}<span class="n">{d.day}</span>'
                             f'<span class="sr">일 {WD[d.weekday()]}요일, 공연 없음</span></span>')
        d += dt.timedelta(days=1)
    legend = "".join(
        f'<li><span class="lg {cls}" aria-hidden="true"><i class="mk"></i></span>'
        f'<span><strong>{name}</strong> {E(text)}</span></li>'
        for cls, name, text in (
            ("c-vhigh", "매우 높음", GRADE_HELP["매우 높음"]),
            ("c-high", "높음", GRADE_HELP["높음"]),
            ("c-low", "영향 작음", GRADE_HELP["영향 작음"]),
            ("c-none", "해당 없음", GRADE_HELP["해당 없음"]),
            ("c-empty", "공연 없음", "숫자만 있는 날은 등록된 공연이 없어요.")))
    return (f'<section class="calendar" aria-labelledby="cal-h">'
            f'<div class="sec-head"><h2 id="cal-h">한눈에 보는 달력</h2>'
            f'<p class="muted period">예보 기간 {_md(start)} ~ {_md(end)}</p></div>'
            f'<div class="cal">{"".join(cells)}</div>'
            f'<ul class="legend">{legend}</ul></section>')


def _hero(days, gen_date, axis, groups):
    """'오늘 예보' 영역(오늘이 예보일이 아니면 '다음 예보일'). 생성 시점 날짜 기준으로 그림. 날짜가 바뀌면 app.js 가 data- 값으로 다시 채움."""
    target = next((e for e in days if e["날짜"] >= gen_date and e["등급"] in FORECAST_GRADES), None)
    kicker, title, band, times, ref, conf, note, href = "오늘 예보", "", "", "", "", "", "", "#list-h"
    if target:
        gap = (dt.date.fromisoformat(target["날짜"]) - dt.date.fromisoformat(gen_date)).days
        if gap:
            g = dt.date.fromisoformat(gen_date)
            kicker = "다음 예보일 · " + ("내일" if gap == 1 else f"{gap}일 뒤")
            note = (NOTE_NONE_TODAY if any(e["날짜"] == gen_date for e in days)
                    else f"오늘({_md(g)})은 올림픽공원에 등록된 공연이 없어요.")
        title = (f'<span class="hero-date">{_kdate_long(target["날짜"])}</span> '
                 f'<span class="hero-badge">{_badge(target["등급"])}</span>')
        band, times = _band(target, axis), _times(target)
        ref, conf = _ref_line(target), _conf(target, groups)
        href = f'#d-{target["날짜"]}'
    return (f'<section class="hero" id="hero" aria-labelledby="hero-h" data-gen-date="{E(gen_date)}" '
            f'data-shown="{E(target["날짜"]) if target else ""}">'
            f'<p class="hero-note"{"" if note else " hidden"}>{E(note)}</p>'
            f'<p class="hero-kicker" id="hero-h">{E(kicker)}</p>'
            f'<p class="hero-empty"{" hidden" if target else ""}>예보 기간 안에 차가 몰릴 만한 공연일이 없어요.</p>'
            f'<div class="hero-body"{"" if target else " hidden"}>'
            f'<h2 class="hero-title">{title}</h2>'
            f'<div class="hero-band">{band}</div>'
            f'<div class="hero-times">{times}</div>'
            f'<p class="hero-ref">{E(ref)}</p>'
            f'<div class="hero-conf">{conf}</div>'
            f'<p class="hero-more"><a class="hero-link" href="{href}">공연 시간표와 근거 보기</a></p>'
            f'</div></section>')


def _index(fc, groups):
    days = fc.get("예보", []) if fc else []
    base = fc.get("생성 기준", {}) if fc else {}
    period = base.get("기간", ["", ""])
    gen_date = (base.get("생성 시각") or period[0] or "")[:10]
    axis = _axis(days)
    return f"""<p class="intro">{INTRO}</p>
<div class="layout">
<div class="side">
{_hero(days, gen_date, axis, groups)}
{_calendar(days, period)}
</div>
<section class="days" aria-labelledby="list-h">
<h2 id="list-h">날짜별 예보</h2>
{_days_list(days, axis, groups)}
</section>
</div>"""


def _page(title, body, updated_iso, status, active):
    stale_note = ("예보가 3일 넘게 갱신되지 않았어요. 공연 일정이 바뀌었을 수 있으니 공연장 공식 안내도 확인해 주세요.")
    fail_note = ""
    if status and status.get("성공") is False:
        fail_note = ('<p class="notice" role="status">최근 자동 갱신에 실패해 마지막으로 성공한 예보를 보여 드려요.</p>')
    nav = "".join(
        f'<a href="{href}"{" aria-current=\"page\"" if key == active else ""}>{label}</a>'
        for key, href, label in (("index", "index.html", "예보"), ("about", "about.html", "이 예보는 어떻게 만들었나요")))
    brand_tag = "h1" if active == "index" else "p"
    skip_list = '\n<a class="skip" href="#list-h">날짜별 예보로 건너뛰기</a>' if active == "index" else ""
    url = SITE_URL if active == "index" else SITE_URL + "about.html"
    desc = f"{SUBTITLE}. 올림픽공원 공연으로 주변에 차가 몰리는 시간을 미리 알려 드려요."
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{desc}">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#f5f6f8" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0f1318" media="(prefers-color-scheme: dark)">
<meta property="og:type" content="website">
<meta property="og:locale" content="ko_KR">
<meta property="og:site_name" content="{TITLE}">
<meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE_URL}assets/og.png?v=1">
<meta property="og:image:width" content="800">
<meta property="og:image:height" content="400">
<meta name="twitter:card" content="summary_large_image">
<link rel="canonical" href="{url}">
<link rel="icon" href="assets/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="assets/apple-touch-icon.png">
<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>
<link rel="stylesheet" href="{FONT_CSS}">
<link rel="stylesheet" href="assets/style.css?v=4">
<script>document.documentElement.className = "js";</script>
</head>
<body class="page-{active}" data-updated="{E(updated_iso or '')}" data-stale-days="{STALE_DAYS}">
<a class="skip" href="#main">본문으로 건너뛰기</a>{skip_list}
<header class="site">
  <div class="brand">
    <{brand_tag} class="site-title"><a href="index.html">{TITLE}</a></{brand_tag}>
    <p class="site-sub">{SUBTITLE}</p>
  </div>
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
<script src="assets/app.js?v=4" defer></script>
</body>
</html>
"""


def _about(rules, bt):
    w_in, w_out = rules["창"]["유입"], rules["창"]["퇴장"]
    i0, i1 = window_clock(19, w_in["상대 시각 범위"])
    o0, o1 = window_clock(19, w_out["상대 시각 범위"])
    gm = rules["등급 후보"][rules["확정 등급 기준"]]["그룹별 등급"]
    groups = sorted(rules["그룹"].items(), key=lambda kv: kv[1]["초과 주차대수 중앙값"])
    trs, cards = [], []
    for k, g in groups:
        exit_rate = g["퇴장 창 적중"] / g["공연일 수"]
        shown = "영향 작음" if gm[k] == GRADE_LABELS[0] else gm[k]
        win = "표시" if exit_rate >= DISPLAY_MIN_EXIT_HIT and shown != "영향 작음" else "표시 안 함"
        cards.append(f'<div class="g-card"><h4>{E(g["이름"])} {_badge(shown)}</h4><dl>'
                     f'<div><dt>공연일</dt><dd>{g["공연일 수"]}일</dd></div>'
                     f'<div><dt>평소보다 늘어난 주차대수(중앙값)</dt><dd>약 {round(g["초과 주차대수 중앙값"] / 10) * 10:,}대</dd></div>'
                     f'<div><dt>나가는 시간 적중</dt><dd>{g["퇴장 창 적중"]}/{g["공연일 수"]} ({exit_rate:.0%})</dd></div>'
                     f'<div><dt>들어오는 시간 적중</dt><dd>{g["유입 창 적중"]}/{g["공연일 수"]} ({g["유입 창 적중"] / g["공연일 수"]:.0%})</dd></div>'
                     f'<div><dt>시간 표시</dt><dd>{win}</dd></div></dl></div>')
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
    return f"""<div class="prose">
<h1>이 예보는 어떻게 만들었나요</h1>

<h2>무엇을 알려 주나요</h2>
<p>올림픽공원 공연일에 주변 도로·주차장으로 <strong>들어오는 차가 많은 시간</strong>과 <strong>나가는 차가 많은 시간</strong>,
그리고 그날이 평소보다 얼마나 붐빌지(등급)를 알려 드려요.</p>

<h2>사용한 데이터</h2>
<p>한국체육산업개발(주) 개방 데이터(문화 공공데이터광장)와 공연예술통합전산망(KOPIS), 예술경영지원센터의 공연 일정을 썼어요.</p>
<ul>
  <li>한국체육산업개발(주) 「올림픽공원 차량입출차, 공연, 날씨정보 등 연계 데이터」(2025년, 시간대별 주차대수)
    (<a href="https://www.data.go.kr/data/15164822/openapi.do">공공데이터포털</a>)</li>
  <li>한국체육산업개발(주) 「올림픽공원 입출차정보(전체구역)」(2025년 일부 기간, 10분 단위 검증용)
    (<a href="https://www.data.go.kr/data/15159093/openapi.do">공공데이터포털</a>)</li>
  <li>(재)예술경영지원센터 공연예술통합전산망(KOPIS) 공연목록·공연상세: 공연장, 공연 기간, 요일별 시작 시각
    (<a href="https://www.kopis.or.kr">www.kopis.or.kr</a>)</li>
</ul>

<h2>어떻게 계산하나요</h2>
<ol>
  <li>공연이 없는 2025년의 날(평일 {base_n.get('평일', 0)}일, 주말·공휴일 {base_n.get('휴무일', 0)}일)로 시간대별 '평소' 주차대수를 만들었어요.</li>
  <li>공연일 {rules['학습 공연일 수']}일마다 평소보다 차가 가장 많이 들어오고 나간 시각을 공연 시작 시각 기준으로 모았어요.</li>
  <li>가장 많이 나온 시각을 중심으로 앞뒤 1시간씩, 3시간 구간을 '많은 시간'으로 정했어요. 예를 들어 19시 시작이면
    들어오는 차는 <span class="nw">{_hour(i0)}~{_hour(i1)}</span>, 나가는 차는 <span class="nw">{_hour(o0)}~{_hour(o1)}</span>에 많아요.</li>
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
<h3 class="g-title">비슷한 날 묶음별 2025년 기록</h3>
<div class="g-cards">{''.join(cards)}</div>
<div class="table-wrap"><table>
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
</ul>
</div>"""


def build_site():
    fc = _load(os.path.join(WEB, "data", "forecast.json"), {})
    status = _load(os.path.join(WEB, "data", "status.json"), {})
    rules = _load(PATHS["rules"])
    bt = _load(PATHS["backtest"])
    groups = {g["이름"]: g for g in rules["그룹"].values()}
    updated = status.get("마지막 성공") or fc.get("생성 기준", {}).get("생성 시각")
    pages = {
        "index.html": (TITLE, _index(fc, groups), "index"),
        "about.html": (f"이 예보는 어떻게 만들었나요 · {TITLE}", _about(rules, bt), "about"),
    }
    for name, (title, body, active) in pages.items():
        with open(os.path.join(WEB, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(_page(title, body, updated, status, active))
