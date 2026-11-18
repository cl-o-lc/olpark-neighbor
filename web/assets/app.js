// 지난 날짜 숨기기, 오늘 표시, 갱신이 오래됐을 때 안내. 자바스크립트가 없어도 내용은 모두 보입니다.
(function () {
  var body = document.body;
  var updated = Date.parse(body.getAttribute("data-updated") || "");
  var staleDays = Number(body.getAttribute("data-stale-days") || "3");
  if (!isNaN(updated) && Date.now() - updated > staleDays * 86400000) {
    var stale = document.getElementById("stale");
    if (stale) stale.hidden = false;
  }
  // 한국 시간 기준 오늘 (YYYY-MM-DD)
  var today = new Date(Date.now() + 9 * 3600000).toISOString().slice(0, 10);
  var days = document.querySelectorAll("[data-date]");
  var hasToday = false;
  for (var i = 0; i < days.length; i++) {
    var d = days[i].getAttribute("data-date");
    if (d < today) {
      days[i].hidden = true;
    } else if (d === today) {
      hasToday = true;
      days[i].classList.add("is-today");
      var tag = days[i].querySelector(".today-tag");
      if (tag) tag.hidden = false;
    }
  }
  var info = document.getElementById("today-info");
  if (info && days.length && !hasToday) info.hidden = false;
})();
