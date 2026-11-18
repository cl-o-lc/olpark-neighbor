"""매일 예보 갱신: KOPIS 오늘부터 60일 → 예보 → 웹 파일.

  python -m engine.update            # 워크플로와 같은 순서로 실행
  python -m engine.update --no-fetch # KOPIS 호출 없이 기존 표로 예보·웹만 다시 만듦(로컬 확인용)

순서
  1) KOPIS 공연목록(서울, 공연시설명 '올림픽')을 오늘부터 60일 치 받아 올림픽공원 공연만 상세 조회
  2) data/agg/kopis_olpark_upcoming.csv 를 다시 씀
  3) output/rules_v0.json 으로 예보 생성 → output/forecast.json, web/data/forecast.json
  4) web/data/status.json 에 갱신 시각 기록, 웹 페이지 생성(engine/web.py)
KOPIS 호출이 실패하면 기존 forecast.json 은 그대로 두고 status.json 에 실패와 시각만 남깁니다(종료 코드 0, 경고 출력).
키는 환경 변수 KEY_KOPIS(워크플로 Secret) 또는 로컬 .env 에서만 읽고, 출력에 남기지 않습니다.
"""
import csv
import datetime as dt
import json
import os
import shutil
import sys

from .config import PATHS, ROOT
from .forecast import build_forecast
from .kopis import KopisError, is_olpark, list_performances, performance_detail, periods, table_row
from .web import build_site

KST = dt.timezone(dt.timedelta(hours=9))
DAYS = 60
WEB_DATA = os.path.join(ROOT, "web", "data")


def _key():
    v = os.environ.get("KEY_KOPIS", "").strip()
    if v:
        return v
    env = os.path.join(ROOT, ".env")
    if os.path.exists(env):
        with open(env, encoding="utf-8") as f:
            for line in f:
                if line.strip().startswith("KEY_KOPIS="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def _dump(obj, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def fetch_upcoming(today, key, holidays):
    end = today + dt.timedelta(days=DAYS - 1)
    ids = {}
    for st, ed in periods(today, end):
        ids.update(list_performances(st, ed, key))
    rows = []
    for pid in sorted(ids):
        d = performance_detail(pid, key)
        if is_olpark(d):
            rows.append(table_row(pid, d, holidays, "HOL 회차: config/holidays_upcoming.json 의 공휴일 반영"))
    if not rows:
        raise KopisError("KOPIS 결과에 올림픽공원 공연이 없음(응답 이상 가능)")
    rows.sort(key=lambda r: (r["시작일"], r["공연ID"]))
    with open(PATHS["upcoming"], "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return len(ids), len(rows)


def run(fetch=True, now=None):
    now = now or dt.datetime.now(KST)
    today = now.date()
    end = today + dt.timedelta(days=DAYS - 1)
    status_path = os.path.join(WEB_DATA, "status.json")
    status = _load_json(status_path, {})
    status.update({"마지막 시도": now.isoformat(timespec="minutes")})
    with open(PATHS["holidays_upcoming"], encoding="utf-8") as f:
        holidays = set(json.load(f)["holidays"])

    ok, msg = True, ""
    if fetch:
        key = _key()
        if not key:
            ok, msg = False, "KEY_KOPIS 가 없어 KOPIS 를 조회하지 못함"
        else:
            try:
                n_list, n_rows = fetch_upcoming(today, key, holidays)
                msg = f"KOPIS 목록 {n_list}건 중 올림픽공원 공연 {n_rows}건"
            except Exception as e:  # 키는 KopisError 안에서 이미 가려짐
                ok, msg = False, str(e)[:300].replace(key, "***")
    else:
        msg = "KOPIS 호출 없이 기존 표로 생성(--no-fetch)"

    if ok:
        with open(PATHS["rules"], encoding="utf-8") as f:
            rules = json.load(f)
        fc = build_forecast(rules, PATHS["upcoming"], PATHS["holidays_upcoming"], today.isoformat(), end.isoformat())
        fc["생성 기준"]["생성 시각"] = now.isoformat(timespec="minutes")
        _dump(fc, PATHS["forecast"])
        _dump(fc, os.path.join(WEB_DATA, "forecast.json"))
        status.update({"성공": True, "메시지": msg, "예보 기간": [today.isoformat(), end.isoformat()]})
        if fetch or "마지막 성공" not in status:  # --no-fetch 는 KOPIS 를 새로 받지 않았으므로 '마지막 성공'을 바꾸지 않음
            status["마지막 성공"] = now.isoformat(timespec="minutes")
    else:
        if not os.path.exists(os.path.join(WEB_DATA, "forecast.json")) and os.path.exists(PATHS["forecast"]):
            shutil.copyfile(PATHS["forecast"], os.path.join(WEB_DATA, "forecast.json"))
        status.update({"성공": False, "메시지": msg})
        print(f"::warning::예보 갱신 실패, 기존 예보 유지: {msg}")
    _dump(status, status_path)
    build_site()
    print(f"예보 갱신 {'성공' if ok else '실패'}: {msg}")
    return ok


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    run(fetch="--no-fetch" not in sys.argv)


if __name__ == "__main__":
    main()
