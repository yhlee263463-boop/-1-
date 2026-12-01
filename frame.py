"""프레임 추출: 영상을 재생하지 않고, 필요한 시각의 장면만 그때그때 꺼낸다.

다른 강의에도 쓰려고 넣은 것
- 슬라이드 영역 찾기: 검은 띠뿐 아니라 회색·흰색 등 '한 가지 색 테두리'도 잘라낸다.
- 화면 비율: 비교용 크기를 슬라이드 영역 비율에 맞춘다 (4:3, 16:9 모두).
- 키프레임 간격이 긴 영상: 건너뛰기가 느리면 한 번 순서대로 읽어 디스크에 저장해 두고 쓴다.
- 자주 바뀌는 영역(교수님 얼굴 화면, 슬라이드 속 동영상)은 비교에서 자동으로 뺀다.
"""
import os
import shutil
import subprocess
import tempfile
import time
from collections import OrderedDict

import cv2
import numpy as np

from compare import diff
from tools import ffmpeg, ffprobe

SMALL_W = 320
SEEK_LIMIT = 0.6      # 한 번 건너뛰는 데 이보다 오래 걸리면 '순서대로 읽기' 방식으로 바꿈
CACHE_MAX = 4000      # 메모리에 들고 있을 작은 장면 수 (약 1GB 이하)


class FrameReader:
    def __init__(self, path, grid=0.5, log=None, sequential=None):
        self.path = path
        self.log = log or (lambda *_: None)
        self.cap = cv2.VideoCapture(path)
        if not self.cap.isOpened():
            raise IOError("영상을 열 수 없어요. 파일이 손상되었거나 지원하지 않는 형식이에요.")
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30
        n = self.cap.get(cv2.CAP_PROP_FRAME_COUNT)
        self.duration = n / self.fps if n > 0 else self._probe_duration()
        self.grid = grid              # 0.5초 단위로만 다룸 (한 장 단위 정확도는 불필요)
        self.cache = OrderedDict()    # 같은 시각을 두 번 읽지 않게 (오래된 것부터 버림)
        self.reads = 0                # 실제로 영상에서 꺼낸 횟수 (효율 측정용)
        self.ignore = None            # 비교에서 뺄 영역 (얼굴 화면 등)
        self.crop = self._find_slide_area()
        self.small = (SMALL_W, int(round(SMALL_W * (self.crop[1] - self.crop[0]) /
                                         (self.crop[3] - self.crop[2]))))
        self.seq = None
        self.touched = set()          # 비교에 실제로 쓴 시각 (효율 측정용)
        if sequential is None:
            sequential = self._seek_cost() > SEEK_LIMIT
        self._want_seq = bool(sequential)   # 실제 읽기는 처음 장면이 필요할 때 (영역이 정해진 뒤)

    # ── 기본 읽기 ──────────────────────────────────────────────
    def _probe_duration(self):
        out = subprocess.run([ffprobe(), "-v", "error", "-show_entries", "format=duration",
                              "-of", "csv=p=0", self.path], capture_output=True, text=True)
        return float(out.stdout.strip())

    def snap(self, t):
        return round(round(t / self.grid) * self.grid, 3)

    def last_time(self):
        return np.floor((self.duration - 0.5) / self.grid) * self.grid

    def _raw(self, t):
        self.cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, f = self.cap.read()
        if not ok:   # 끝 근처에서 실패하면 조금 앞에서 다시
            self.cap.set(cv2.CAP_PROP_POS_MSEC, max(0, t - 1) * 1000)
            ok, f = self.cap.read()
        if not ok:
            raise IOError(f"{t:.1f}초 장면을 읽지 못했어요")
        return f

    def _seek_cost(self):
        ts = [self.duration * r for r in (0.31, 0.62, 0.17, 0.83)]
        t0 = time.time()
        for t in ts:
            self._raw(t)
        cost = (time.time() - t0) / len(ts)
        self.log(f"  건너뛰기 1회 {cost:.2f}초")
        return cost

    # ── 슬라이드 영역 ─────────────────────────────────────────
    def _find_slide_area(self):
        """한 가지 색으로 된 바깥 테두리(검정·회색·흰색 무엇이든)를 네 방향에서 각각 잘라낸다.
        여러 시각의 장면에서 '모든 장면에서 그 변의 색과 같은' 줄만 테두리로 본다."""
        frames = np.stack([cv2.cvtColor(self._raw(self.duration * r), cv2.COLOR_BGR2GRAY).astype(np.int16)
                           for r in (0.15, 0.35, 0.55, 0.75, 0.9)])
        _, h, w = frames.shape
        self.frame_size = (h, w)

        def plain(lines, color):            # lines: (장면, 줄 길이) → 거의 전부 color인가
            return (np.abs(lines - color) <= 12).mean() > 0.98

        def trim(get, n):
            color = int(np.median(get(0)))
            k = 0
            while k < n * 0.4 and plain(get(k), color):
                k += 1
            return k

        top = trim(lambda i: frames[:, i, :], h)
        bottom = trim(lambda i: frames[:, h - 1 - i, :], h)
        left = trim(lambda i: frames[:, :, i], w)
        right = trim(lambda i: frames[:, :, w - 1 - i], w)
        return top, h - bottom, left, w - right

    def set_crop(self, rect):
        """교안 위치 정렬 결과(화면 전체 기준 사각형)를 슬라이드 영역으로 쓴다."""
        y0, y1, x0, x1 = rect
        H, W = self.frame_size
        self.crop = (max(0, y0), min(H, y1), max(0, x0), min(W, x1))
        self.small = (SMALL_W, int(round(SMALL_W * (self.crop[1] - self.crop[0]) /
                                         (self.crop[3] - self.crop[2]))))
        self.cache.clear()
        if self.seq is not None:
            self.close()
            self.seq = None

    # ── 키프레임 간격이 긴 영상: 순서대로 한 번 읽어 두기 ─────────────
    def _load_sequential(self):
        y0, y1, x0, x1 = self.crop
        w, h = self.small
        n = int(self.last_time() / self.grid) + 1
        self.log(f"  건너뛰기가 느린 영상이라 {self.grid}초 간격 장면 {n}개를 순서대로 읽어 둬요")
        self._tmpdir = tempfile.mkdtemp(prefix="slidecut_")
        mm = np.lib.format.open_memmap(os.path.join(self._tmpdir, "frames.npy"), mode="w+",
                                       dtype=np.uint8, shape=(n, h, w, 3))
        cmd = [ffmpeg(), "-v", "error", "-i", self.path, "-vf",
               f"crop={x1-x0}:{y1-y0}:{x0}:{y0},fps={1/self.grid},scale={w}:{h}:flags=area",
               "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
        size = w * h * 3
        i = 0
        while i < n:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            mm[i] = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
            i += 1
        proc.stdout.close()
        proc.wait()
        for j in range(i, n):          # 끝부분이 모자라면 마지막 장면으로 채움
            mm[j] = mm[i - 1]
        self.seq = mm
        self.reads = i

    def close(self):
        if getattr(self, "_tmpdir", None):
            shutil.rmtree(self._tmpdir, ignore_errors=True)

    # ── 장면 꺼내기 ───────────────────────────────────────────
    def whole(self, t):
        """잘라내지 않은 화면 전체 (BGR)."""
        return self._raw(min(max(t, 0), self.duration - 0.2))

    def full(self, t):
        """원본 해상도의 슬라이드 영역 (BGR). OCR·대표 이미지용."""
        y0, y1, x0, x1 = self.crop
        return self._raw(min(max(t, 0), self.duration - 0.2))[y0:y1, x0:x1]

    def get(self, t):
        """비교용 작은 장면 (RGB)."""
        t = self.snap(min(max(t, 0), self.last_time()))
        self.touched.add(t)
        if self._want_seq and self.seq is None:
            self._load_sequential()
        if self.seq is not None:
            return self.seq[min(int(round(t / self.grid)), len(self.seq) - 1)]
        if t in self.cache:
            self.cache.move_to_end(t)
            return self.cache[t]
        self.reads += 1
        small = cv2.resize(self.full(t), self.small, interpolation=cv2.INTER_AREA)
        img = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        self.cache[t] = img
        if len(self.cache) > CACHE_MAX:
            self.cache.popitem(last=False)
        return img

    def diff(self, a, b):
        return diff(a, b, self.ignore)

    # ── 자주 바뀌는 영역 찾기 ─────────────────────────────────
    def find_busy_area(self, pairs=30, gap=1.0):
        """1초 간격 장면 쌍 여러 개를 비교해, 절반 넘게 바뀌는 곳(얼굴 화면·동영상)을 찾는다.
        슬라이드 전환은 드물어서 여기에 거의 걸리지 않는다."""
        span = self.last_time() - gap
        cnt = None
        for k in range(pairs):
            t = self.snap(span * (k + 0.5) / pairs)
            a, b = self.get(t), self.get(t + gap)
            ch = np.abs(cv2.cvtColor(a, cv2.COLOR_RGB2GRAY).astype(np.int16) -
                        cv2.cvtColor(b, cv2.COLOR_RGB2GRAY).astype(np.int16)) > 25
            cnt = ch.astype(np.int32) if cnt is None else cnt + ch
        busy = (cnt / pairs) > 0.4
        busy = cv2.dilate(busy.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
        ratio = float(busy.mean())
        if 0.002 < ratio < 0.5:
            self.ignore = busy
        return ratio
