"""페이지 매칭: 영상 구간이 PDF 몇 쪽인지 연결한다. 그림 비교 + 글자 비교를 둘 다 계산.

다른 강의에도 쓰려고 넣은 것
- 교안 위치 정렬(align): 녹화 화면 안에서 슬라이드가 조금 작게·비켜서 보이는 경우
  (발표자 보기, 회의 프로그램 창, 여백) 교안 쪽과 가장 잘 맞는 위치·크기를 한 번 찾는다.
- 얼굴 화면 등 자주 바뀌는 영역은 그림 비교에서도 뺀다.
"""
import cv2
import numpy as np
import pymupdf
from rapidfuzz import fuzz

from compare import diff

LOW_CONFIDENCE = 0.6   # 점수가 이보다 낮거나 1·2등 차이가 작으면 '미확정'


def render_pages(pdf_path, size):
    doc = pymupdf.open(pdf_path)
    out = []
    for p in doc:
        pix = p.get_pixmap(matrix=pymupdf.Matrix(size[0] / p.rect.width, size[1] / p.rect.height))
        im = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n)[..., :3]
        out.append(cv2.resize(im, size))
    return out


def render_gray(pdf_path, width):
    doc = pymupdf.open(pdf_path)
    out = []
    for p in doc:
        z = width / p.rect.width
        pix = p.get_pixmap(matrix=pymupdf.Matrix(z, z), colorspace=pymupdf.csGRAY)
        out.append(np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w).copy())
    return out


def align(reader, pdf_path, samples=4, max_pages=15, log=None):
    """녹화 화면 '전체'에서 교안 쪽이 놓인 사각형을 찾는다 (여러 크기로 맞춰보기).
    발표자 보기·회의 프로그램 창·여백 때문에 슬라이드가 작게/비켜서 보이거나,
    반대로 흰 여백이 테두리로 잘못 잘린 경우를 바로잡는다."""
    W = 640
    H_full, W_full = reader.frame_size
    frames = []
    for k in range(samples):
        t = reader.last_time() * (k + 0.5) / samples
        f = cv2.cvtColor(reader.whole(t), cv2.COLOR_BGR2GRAY)
        frames.append(cv2.resize(f, (W, int(round(W * H_full / W_full))), interpolation=cv2.INTER_AREA))
    fh, fw = frames[0].shape
    k = W_full / fw                                           # 작은 그림 → 원본 좌표
    y0, y1, x0, x1 = [int(round(v / k)) for v in reader.crop]
    pages = render_gray(pdf_path, W)[:max_pages]
    best, current = (-1, None, None, None), -1

    def try_scale(pg, pi, fit, scale):
        nonlocal best
        tw, th = int(pg.shape[1] * fit * scale), int(pg.shape[0] * fit * scale)
        if th > fh or tw > fw or th < 20:
            return
        tpl = cv2.resize(pg, (tw, th), interpolation=cv2.INTER_AREA)
        for f in frames:
            r = cv2.matchTemplate(f, tpl, cv2.TM_CCOEFF_NORMED)
            _, mx, _, loc = cv2.minMaxLoc(r)
            if mx > best[0]:
                best = (mx, (loc[1], loc[1] + th, loc[0], loc[0] + tw), pi, scale)

    for pi, pg in enumerate(pages):
        # 지금 영역 그대로일 때의 일치도
        cur = cv2.resize(pg, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA)
        for f in frames:
            current = max(current, float(cv2.matchTemplate(f[y0:y1, x0:x1], cur, cv2.TM_CCOEFF_NORMED)[0, 0]))
        fit = min(fw / pg.shape[1], fh / pg.shape[0])          # 화면 안에 꽉 차게 넣는 배율
        for scale in np.arange(1.0, 0.39, -0.03):              # 1차: 크게 훑기
            try_scale(pg, pi, fit, scale)
    if best[2] is not None:                                     # 2차: 가장 잘 맞은 크기 근처를 촘촘히
        pg = pages[best[2]]
        fit = min(fw / pg.shape[1], fh / pg.shape[0])
        for scale in np.arange(best[3] - 0.03, best[3] + 0.031, 0.005):
            try_scale(pg, best[2], fit, scale)
    score, rect = best[0], best[1]
    if rect is None:
        return None
    rect = tuple(int(round(v * k)) for v in rect)
    if log:
        log(f"  교안 위치 정렬: 일치도 {score:.2f} (지금 영역 {current:.2f}) → 사각형 {rect}")
    if score >= 0.5 and score >= current - 0.02:
        reader.set_crop(rect)
        return rect
    return None


def _nospace(s):
    return "".join((s or "").split())


def match_segment(frame_small, ocr_text, page_imgs, page_texts, prev_page=None,
                  ocr_title="", page_titles=None, ignore=None):
    """각 쪽 점수 계산 → 가장 비슷한 쪽. 직전 쪽 근처면 약간 가산(강의는 대개 순서대로 진행)."""
    diffs = [diff(frame_small, img, ignore) for img in page_imgs]
    rows = []
    for i, (d, txt) in enumerate(zip(diffs, page_texts), start=1):
        img_sim = 1 - min(d / 0.06, 1)                                   # 0~1
        # 슬라이드끼리 본문이 거의 같을 수 있어서, 제목(끝 번호 포함) 비교를 함께 쓴다
        body = fuzz.ratio(_nospace(ocr_text), _nospace(txt)) / 100 if ocr_text else 0
        head = (fuzz.ratio(_nospace(ocr_title), _nospace(page_titles[i - 1])) / 100
                if ocr_title and page_titles and page_titles[i - 1] else 0)
        txt_sim = 0.5 * body + 0.5 * head
        near = 0.05 if prev_page and 0 <= i - prev_page <= 1 else 0
        rows.append({"page": i, "image": round(img_sim, 3), "text": round(txt_sim, 3),
                     "score": round(0.7 * img_sim + 0.3 * txt_sim + near, 3)})
    rows.sort(key=lambda r: -r["score"])
    best, second = rows[0], rows[1] if len(rows) > 1 else {"score": 0}
    confident = best["score"] - second["score"] > 0.05 and best["score"] > LOW_CONFIDENCE
    by_image = max(rows, key=lambda r: r["image"])["page"]
    by_text = max(rows, key=lambda r: r["text"])["page"]
    return {"page": best["page"] if confident else None, "best": best, "second": second,
            "by_image": by_image, "by_text": by_text}
