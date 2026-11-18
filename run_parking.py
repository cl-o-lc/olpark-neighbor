"""③ 입출차정보 전체 수집을 끝날 때까지 돌리는 실행기. Claude Code 와 무관하게 별도 터미널에서 돌릴 수 있습니다.

- fetch_paged.py 를 60초 간격, 하루 시도 900회 상한으로 실행합니다.
- 같은 페이지 5회 연속 실패로 fetch_paged.py 가 멈추면 5분 쉬고 그 페이지부터 다시 실행합니다.
- 오늘 시도가 900회에 이르면 다음 날 0시 1분까지 기다렸다가 이어 갑니다.
- 받은 행 수가 totalCount 에 이르면 끝냅니다.
- 중복 실행 방지: data/raw/parking/run.lock 에 1분마다 생존 신호를 남기고, 신호가 5분 안이면 새 실행기는 바로 끝납니다.
- Windows 에서는 실행 중 '유휴 절전'에 들어가지 않도록 요청합니다(실행기가 끝나면 자동으로 풀림).
  덮개를 닫거나 전원 버튼·수동 절전·배터리 부족으로 자는 것은 막지 못합니다.
- 기록: data/raw/parking/run_auto.log (현황은 python parking_status.py)

사용: python run_parking.py
"""
import datetime as dt
import glob
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "data", "raw", "parking")
LOG = os.path.join(OUT, "run_auto.log")
LOCK = os.path.join(OUT, "run.lock")
URL = "https://api.kcisa.kr/openapi/API_CPM_008/request"
ROWS, INTERVAL, BUDGET, RETRY_WAIT = 10000, 60, 900, 300
STALE_SEC = 300


def total_count():
    root = ET.parse(os.path.join(OUT, "probe_page1_rows10000.xml")).getroot()
    return int(root.findtext(".//totalCount"))


def pages_done():
    return len(glob.glob(os.path.join(OUT, "page_*.csv")))


def attempts_today():
    today = dt.date.today().isoformat()
    path = os.path.join(OUT, "_calls.log")
    if not os.path.exists(path):
        return 0
    with open(path, encoding="utf-8") as f:
        return sum(1 for line in f if line.startswith(today))


def note(msg):
    line = f"[{dt.datetime.now().isoformat(timespec='seconds')}] {msg}"
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line, flush=True)


def heartbeat():
    with open(LOCK, "w", encoding="utf-8") as f:
        f.write(f"pid={os.getpid()} at={dt.datetime.now().isoformat(timespec='seconds')}\n")


def other_runner_alive():
    return os.path.exists(LOCK) and time.time() - os.path.getmtime(LOCK) < STALE_SEC


def keep_awake():
    """Windows: 이 프로세스가 도는 동안 유휴 절전 방지 요청(ES_CONTINUOUS | ES_SYSTEM_REQUIRED). 끝나면 자동 해제."""
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
            return True
        except Exception:
            return False
    return False


def sleep_with_heartbeat(seconds):
    end = time.time() + seconds
    while time.time() < end:
        heartbeat()
        time.sleep(min(60, max(1, end - time.time())))


def main():
    if other_runner_alive():
        print("다른 실행기가 이미 돌고 있습니다(run.lock 신호가 5분 안). 이 실행은 끝냅니다.")
        return
    heartbeat()
    awake = keep_awake()
    total = total_count()
    need = -(-total // ROWS)
    note(f"시작(pid {os.getpid()}): 받은 페이지 {pages_done()}/{need}, 유휴 절전 방지 요청 {'함' if awake else '안 함'}")
    try:
        while pages_done() < need:
            if attempts_today() >= BUDGET:
                now = dt.datetime.now()
                wake = dt.datetime.combine(now.date() + dt.timedelta(days=1), dt.time(0, 1))
                note(f"오늘 시도 {attempts_today()}회로 상한 도달. {wake.isoformat(timespec='minutes')}까지 대기")
                sleep_with_heartbeat(max(60, (wake - now).total_seconds()))
                continue
            with open(LOG, "a", encoding="utf-8") as f:
                p = subprocess.Popen(
                    [sys.executable, os.path.join(ROOT, "fetch_paged.py"), "--name", "parking", "--key-var", "KEY_PARKING",
                     "--url", URL, "--rows", str(ROWS), "--daily-budget", str(BUDGET), "--interval", str(INTERVAL)],
                    stdout=f, stderr=f, cwd=ROOT)
                while p.poll() is None:
                    heartbeat()
                    time.sleep(30)
            if p.returncode != 0:
                note(f"fetch_paged 종료코드 {p.returncode} (연속 실패 등). {RETRY_WAIT}초 뒤 다시 실행. 받은 페이지 {pages_done()}/{need}")
                sleep_with_heartbeat(RETRY_WAIT)
        note(f"완료: 받은 페이지 {pages_done()}/{need}")
    finally:
        if os.path.exists(LOCK):
            os.remove(LOCK)


if __name__ == "__main__":
    main()
