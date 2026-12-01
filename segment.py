"""구간 처리: 슬라이드가 바뀌는 순간을 찾는다.

감소정복 ①  전환 검출 — 간격을 1,2,4,8…초로 두 배씩 늘리며 다른 장면을 찾고(갤로핑),
            찾으면 그 사이를 반씩 좁혀(이진 탐색) 바뀐 순간을 0.5초 단위로 확정한다.
감소정복 ②  기준값 자동 보정 — 가능한 기준값 범위의 가운데를 시험해, 너무 많이 잡히면
            큰 쪽 절반으로, 너무 적게 잡히면 작은 쪽 절반으로 범위를 줄인다.
"""
import math


MAX_STEP = 10.0     # 두 배씩 늘리는 간격의 상한 (빠르게 넘긴 슬라이드를 놓치지 않게)
STABLE = 1.5        # 바뀐 뒤 이만큼 그대로여야 진짜 전환 (서서히 바뀌는 효과 대비)


def _settle(reader, t, th, end):
    """t 이후 STABLE초 동안 그대로인 첫 시각 (전환 효과 중간 장면 건너뛰기)."""
    while t + STABLE < end and reader.diff(reader.get(t), reader.get(t + STABLE)) > th:
        t = reader.snap(t + reader.grid)
    return t


def detect(reader, th, log=None):
    """구간 시작 시각 목록을 돌려준다. 첫 구간은 항상 0초에서 시작."""
    g = reader.grid
    end = reader.last_time()                       # 격자에 맞춘 마지막 시각
    starts = [0.0]
    cur = _settle(reader, 0.0, th, end)          # 영상 시작의 검은 화면·페이드 건너뛰기
    while True:
        ref = reader.get(cur)
        same, step = cur, 1.0
        # ① 두 배씩 늘리기: 다른 장면이 나올 때까지
        while True:
            t = reader.snap(min(same + step, end))
            if reader.diff(ref, reader.get(t)) > th:
                break
            same = t
            if t >= end:
                return starts
            step = min(step * 2, MAX_STEP)
        lo, hi = same, t                         # lo: 같음, hi: 다름
        # ① 반씩 좁히기
        while hi - lo > g:
            mid = reader.snap((lo + hi) / 2)
            if mid in (lo, hi):
                break
            if reader.diff(ref, reader.get(mid)) > th:
                hi = mid
            else:
                lo = mid
        starts.append(hi)
        if log:
            log(f"  전환 {hi:7.1f}초  (탐색 {same:.1f}~{t:.1f}초 → 이진 탐색)")
        cur = _settle(reader, hi, th, end)
        if cur >= end:
            return starts


def calibrate(reader, lo=0.001, hi=0.3, min_rate=0.2, max_rate=4.0, max_iter=12, log=None):
    """② 기준값 자동 보정. 판단 기준은 '1분당 전환 수'.
    min_rate 미만이면 둔감(기준값을 낮춤), max_rate 초과면 예민(기준값을 높임).
    기준값은 비율이라 로그 눈금의 가운데를 시험한다."""
    minutes = reader.duration / 60
    history = []
    for _ in range(max_iter):
        th = math.sqrt(lo * hi)                  # 로그 눈금의 가운데
        starts = detect(reader, th)
        rate = (len(starts) - 1) / minutes
        history.append((th, len(starts) - 1, rate))
        if log:
            log(f"  기준값 {th:.4f} → 전환 {len(starts)-1}개 (1분당 {rate:.2f})")
        if rate > max_rate:
            lo = th                               # 예민 → 작은 쪽 절반 버림
        elif rate < min_rate:
            hi = th                               # 둔감 → 큰 쪽 절반 버림
        else:
            return th, starts, history
    return th, starts, history
