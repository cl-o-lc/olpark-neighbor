// 보조 기능만 합니다: 오늘 표시, '지금' 선, 지난 날 흐리게 하기(달력)·숨기기(목록), 날짜가 바뀐 뒤 '오늘 예보' 영역 다시 채우기,
// 갱신 지연 안내. 자바스크립트가 없어도 모든 날짜의 예보는 그대로 보입니다.
(function () {
  var KST = 9 * 3600000;
  // 한국 시각을 UTC 필드에 담은 Date
  function now() { return new Date(Date.now() + KST); }
  function iso(d) { return d.toISOString().slice(0, 10); }
  function parse(s) { return new Date(s + "T00:00:00Z"); }
  function hourText(h) { h = Number(h); return h < 24 ? h + "시" : "다음 날 " + (h - 24) + "시"; }

  var body = document.body;
  var updated = Date.parse(body.getAttribute("data-updated") || "");
  var staleDays = Number(body.getAttribute("data-stale-days") || "3");
  if (!isNaN(updated) && Date.now() - updated > staleDays * 86400000) {
    var stale = document.getElementById("stale");
    if (stale) stale.hidden = false;
  }

  var hero = document.getElementById("hero");
  var days = document.querySelectorAll(".day[data-date]");
  var cells = document.querySelectorAll("[data-cal]");
  var FORECAST = { "매우 높음": 1, "높음": 1, "보통": 1, "영향 작음": 1 };
  var WD = "일월화수목금토";
  var marked = null;

  function markDays(today) {
    var i, d;
    for (i = 0; i < days.length; i++) {
      d = days[i].getAttribute("data-date");
      days[i].hidden = d < today;   // 지난 날은 목록에서 숨김
      days[i].classList.toggle("is-today", d === today);
      var tag = days[i].querySelector(".today-tag");
      if (tag) tag.hidden = d !== today;
    }
    var weeks = document.querySelectorAll(".week");
    for (i = 0; i < weeks.length; i++) weeks[i].hidden = !weeks[i].querySelector(".day:not([hidden])");
    for (i = 0; i < cells.length; i++) {
      d = cells[i].getAttribute("data-cal");
      cells[i].classList.toggle("is-past", d < today);   // 달력의 지난 날은 흐리게
      if (cells[i].tagName === "A") {
        if (d < today) { cells[i].setAttribute("aria-disabled", "true"); cells[i].setAttribute("tabindex", "-1"); }
        else { cells[i].removeAttribute("aria-disabled"); cells[i].removeAttribute("tabindex"); }
      }
      cells[i].classList.toggle("is-today", d === today);
      if (d === today) cells[i].setAttribute("aria-current", "date");
      else cells[i].removeAttribute("aria-current");
    }
  }

  function setText(sel, text) {
    var el = hero.querySelector(sel);
    if (el) el.textContent = text;
    return el;
  }

  // '오늘 예보' 영역을 목록의 data- 값으로 다시 채움 (열어 본 날짜가 생성 날짜와 다를 때)
  function fillHero(today) {
    var target = null, i;
    for (i = 0; i < days.length; i++) {
      if (days[i].getAttribute("data-date") >= today && FORECAST[days[i].getAttribute("data-grade")]) { target = days[i]; break; }
    }
    hero.querySelector(".hero-empty").hidden = !!target;
    hero.querySelector(".hero-body").hidden = !target;
    if (!target) { setText(".hero-kicker", "오늘 예보"); return; }
    var a = function (k) { return target.getAttribute("data-" + k); };
    var date = a("date"), t = parse(date), n = parse(today);
    var gap = Math.round((t - n) / 86400000);
    setText(".hero-kicker", gap === 0 ? "오늘 예보" : "다음 예보일 · " + (gap === 1 ? "내일" : gap + "일 뒤"));
    setText(".hero-date", (t.getUTCMonth() + 1) + "월 " + t.getUTCDate() + "일 " + WD[t.getUTCDay()] + "요일");
    var badge = hero.querySelector(".hero-badge"), src = target.querySelector(".badge");
    badge.innerHTML = src ? src.outerHTML : "";
    var slot = target.querySelector(".band-slot");
    hero.querySelector(".hero-band").innerHTML = slot ? slot.innerHTML : "";
    var times = hero.querySelector(".hero-times");
    if (a("in-start") !== null) {
      times.innerHTML = '<dl class="times"><div><dt>들어오는 차가 많은 시간</dt><dd></dd></div>' +
        "<div><dt>나가는 차가 많은 시간</dt><dd></dd></div></dl>";
      var dd = times.querySelectorAll("dd");
      dd[0].textContent = hourText(a("in-start")) + "~" + hourText(a("in-end"));
      dd[1].textContent = hourText(a("out-start")) + "~" + hourText(a("out-end"));
    } else {
      times.innerHTML = "";
    }
    setText(".hero-ref", a("ref-start") ? a("ref-venue") + " · " + a("ref-start") + " 시작" : "");
    var conf = hero.querySelector(".hero-conf");
    if (a("conf")) {
      var li = '<li><span class="meter" aria-hidden="true"><i></i></span><span></span></li>';
      conf.innerHTML = '<ul class="conf">' + li + (a("conf2") ? li : "") + "</ul>";
      var rows = conf.querySelectorAll("li");
      rows[0].querySelector("i").style.width = a("conf-rate") + "%";
      rows[0].lastChild.textContent = a("conf");
      if (rows[1]) {
        rows[1].querySelector("i").style.width = a("conf2-rate") + "%";
        rows[1].lastChild.textContent = a("conf2");
      }
    } else {
      conf.innerHTML = "";
    }
    var note = hero.querySelector(".hero-note");
    note.hidden = gap === 0;
    // 오늘 '해당 없음' 날(공연은 있지만 주차 영향 기록이 없음)이면 그 사실을, 공연이 없으면 없다고 알림
    note.textContent = gap === 0 ? "" : (document.getElementById("d-" + today)
      ? "오늘은 주차 영향 기록이 없는 공연만 있어요."
      : "오늘(" + (n.getUTCMonth() + 1) + "월 " + n.getUTCDate() + "일)은 올림픽공원에 등록된 공연이 없어요.");
    hero.querySelector(".hero-link").setAttribute("href", "#" + target.id);
    hero.setAttribute("data-shown", date);
  }

  // '지금' 선: 오늘 띠(첫 화면과 오늘 카드)에만. 축 범위 밖이면 그리지 않음
  function drawNow(t, today) {
    var old = document.querySelectorAll(".mark-now, .band-now"), i;
    for (i = 0; i < old.length; i++) old[i].parentNode.removeChild(old[i]);
    var labeled = document.querySelectorAll(".band[data-label]");
    for (i = 0; i < labeled.length; i++) {
      labeled[i].setAttribute("aria-label", labeled[i].getAttribute("data-label"));
      labeled[i].removeAttribute("data-label");
    }
    var bands = [];
    var card = document.getElementById("d-" + today);
    if (card && card.querySelector(".band")) bands.push(card.querySelector(".band"));
    if (hero && hero.getAttribute("data-shown") === today && hero.querySelector(".band")) bands.push(hero.querySelector(".band"));
    var h = t.getUTCHours() + t.getUTCMinutes() / 60;
    var hh = ("0" + t.getUTCHours()).slice(-2) + ":" + ("0" + t.getUTCMinutes()).slice(-2);
    for (i = 0; i < bands.length; i++) {
      var lo = Number(bands[i].getAttribute("data-axis-start")), hi = Number(bands[i].getAttribute("data-axis-end"));
      if (!(h >= lo && h <= hi)) continue;
      var left = ((h - lo) / (hi - lo) * 100).toFixed(2) + "%";
      var line = document.createElement("i");
      line.className = "mark-now";
      line.style.left = left;
      bands[i].querySelector(".band-track").appendChild(line);
      var row = document.createElement("div");
      row.className = "band-now";
      row.setAttribute("aria-hidden", "true");
      var label = document.createElement("span");
      label.className = "now-label";
      label.style.left = left;
      label.textContent = "지금 " + hh;
      row.appendChild(label);
      bands[i].appendChild(row);
      var base = bands[i].getAttribute("aria-label") || "";
      bands[i].setAttribute("data-label", base);
      bands[i].setAttribute("aria-label", base + ", 지금 " + hh);
    }
  }

  // 넓은 화면: 왼쪽 단이 화면보다 길면 단의 아래 끝이 화면 아래에 닿는 위치에서 멈추게 높이를 알려 줌 (style.css 의 .js .side)
  function sideHeight() {
    var side = document.querySelector(".side");
    if (side) document.documentElement.style.setProperty("--side-h", side.offsetHeight + "px");
  }

  function tick() {
    var t = now(), today = iso(t);
    if (today !== marked) {
      markDays(today);
      if (hero) {
        if (!hero.getAttribute("data-shown")) {
          var link = hero.querySelector(".hero-link");
          var shown = link && !hero.querySelector(".hero-body").hidden ? link.getAttribute("href").replace("#d-", "") : "";
          hero.setAttribute("data-shown", /^\d{4}-/.test(shown) ? shown : "");
        }
        if (today !== hero.getAttribute("data-gen-date") || marked !== null) fillHero(today);
      }
      marked = today;
    }
    drawNow(t, today);
    sideHeight();
  }

  tick();
  setInterval(tick, 60000);
  window.addEventListener("resize", sideHeight);
})();
