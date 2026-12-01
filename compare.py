"""두 장면이 얼마나 다른지 (0~1).

- 교수님 펜 필기: 한쪽 장면에만 있는 '색 있는 선'은 비교에서 뺀다.
  (두 장면에 모두 있는 색 = 슬라이드 원래 색이라 그대로 비교 → 색이 많은 슬라이드도 OK)
- 재생기 조작 막대: 화면 맨 아래 띠는 뺀다.
- ignore: 얼굴 화면처럼 계속 바뀌는 영역 (frame.find_busy_area가 찾아 줌)
"""
import cv2
import numpy as np

KERNEL = np.ones((5, 5), np.uint8)
BOTTOM_IGNORE = 0.06  # 아래 6%: 재생기 조작 막대가 떠오르는 자리
PIXEL_DELTA = 40      # 밝기가 이만큼 넘게 달라야 '바뀐 픽셀'


def _prep(rgb):
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    ink = ((hsv[..., 1] > 60) & (hsv[..., 2] > 40)).astype(np.uint8)  # 채도 높은 픽셀
    ink = cv2.dilate(ink, KERNEL) > 0
    gray = cv2.GaussianBlur(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32), (5, 5), 0)
    return gray, ink


def diff(a, b, ignore=None):
    """바뀐 픽셀 비율."""
    if a.shape != b.shape:
        b = cv2.resize(b, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_AREA)
    ga, ia = _prep(a)
    gb, ib = _prep(b)
    keep = ~(ia ^ ib)                       # 한쪽에만 있는 색 = 새로 그은 펜 자국
    keep[int(keep.shape[0] * (1 - BOTTOM_IGNORE)):] = False
    if ignore is not None:
        if ignore.shape != keep.shape:
            ignore = cv2.resize(ignore.astype(np.uint8), (keep.shape[1], keep.shape[0])) > 0
        keep &= ~ignore
    changed = (np.abs(ga - gb) > PIXEL_DELTA) & keep
    return float(changed.sum() / max(keep.sum(), 1))
