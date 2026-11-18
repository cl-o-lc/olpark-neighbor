"""작은 통계 함수들. 외부 라이브러리 없이 같은 입력에 같은 결과를 냅니다."""
import statistics
from collections import Counter


def median(xs):
    return statistics.median(xs) if xs else None


def quartiles(xs):
    """(Q1, 중앙값, Q3). inclusive 방식."""
    xs = sorted(xs)
    if not xs:
        return None, None, None
    if len(xs) == 1:
        return xs[0], xs[0], xs[0]
    q1, q2, q3 = statistics.quantiles(xs, n=4, method="inclusive")
    return q1, q2, q3


def mode_int(xs):
    """가장 많이 나온 정수. 동률이면 0에 가까운 값, 그다음 작은 값."""
    c = Counter(xs)
    top = max(c.values())
    return sorted([x for x, n in c.items() if n == top], key=lambda x: (abs(x), x))[0]


def _ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman(x, y):
    """동순위 평균 순위를 쓰는 스피어만 순위상관. 계산 불가면 None."""
    if len(x) < 3:
        return None
    rx, ry = _ranks(x), _ranks(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = sum((a - mx) ** 2 for a in rx)
    vy = sum((b - my) ** 2 for b in ry)
    if vx == 0 or vy == 0:
        return None
    return cov / (vx * vy) ** 0.5
