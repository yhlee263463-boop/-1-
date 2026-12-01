"""OCR: 구간 대표 장면에서 글자를 읽어 제목·본문을 뽑는다 (Tesseract kor+eng).

제목 위치를 고정하지 않고, 위쪽 40% 안에서 '글자 높이가 가장 큰 줄'을 제목으로 본다.
그 줄만 잘라 2배 확대해 다시 읽으면 더 정확하다.
"""
import re

import cv2
import pytesseract
from pytesseract import Output

from tools import find_tesseract, tessdata_dir

LANG = "kor+eng"


_tess = find_tesseract()
if _tess:
    pytesseract.pytesseract.tesseract_cmd = _tess
_TD = tessdata_dir()
if _TD:                                   # 프로그램 폴더의 한국어 데이터 사용 (경로에 공백이 있어도 안전하게 환경변수로)
    import os
    os.environ["TESSDATA_PREFIX"] = _TD
EXTRA = ""


def _clean(s):
    s = re.sub(r"\s+", " ", s or "").strip()
    # Tesseract가 한글을 '프 로 그 램'처럼 한 글자씩 띄우는 경우 붙이기
    return re.sub(r"(?<![가-힣])((?:[가-힣] ){2,}[가-힣])(?![가-힣])", lambda m: m.group(1).replace(" ", ""), s)


def lines(img_bgr, psm=3):
    """글자 줄 목록: [{text, top, height, left, width}] (위→아래)."""
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    d = pytesseract.image_to_data(gray, lang=LANG, config=f"{EXTRA}--psm {psm}", output_type=Output.DICT)
    rows = {}
    for i, w in enumerate(d["text"]):
        if not w.strip() or float(d["conf"][i]) < 30:
            continue
        k = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
        rows.setdefault(k, []).append((d["left"][i], d["top"][i], d["width"][i], d["height"][i], w))
    out = []
    for words in rows.values():
        words.sort()
        hmed = sorted(x[3] for x in words)[len(words) // 2]
        piece = [words[0]]
        for prev, cur in zip(words, words[1:]):
            if cur[0] - (prev[0] + prev[2]) > hmed * 2.5:   # 멀리 떨어진 글자는 다른 줄 조각
                out.append(piece)
                piece = []
            piece.append(cur)
        out.append(piece)
    res = []
    for p in out:
        top = min(x[1] for x in p)
        res.append({"text": _clean(" ".join(x[4] for x in p)), "top": top,
                    "height": max(x[1] + x[3] for x in p) - top, "left": p[0][0],
                    "width": p[-1][0] + p[-1][2] - p[0][0]})
    return sorted(res, key=lambda x: (x["top"], x["left"]))


def _letters(s):
    return len(re.sub(r"[^0-9A-Za-z가-힣]", "", s))


def _is_word(s):
    return len(re.sub(r"[^0-9A-Za-z가-힣]", "", s)) >= 2


def read_title(img_bgr):
    h, w = img_bgr.shape[:2]
    band_h = int(h * 0.25)        # 1순위: 위쪽 25% 띠만 따로 읽기 (전체 배치 분석이 제목을 놓치는 경우 대비)
    found = [l for l in lines(img_bgr[:band_h], psm=6) if _is_word(l["text"]) and _letters(l["text"]) >= 4]
    if not found:
        found = [l for l in lines(img_bgr) if _is_word(l["text"])]
    if not found:   # 표지처럼 배치가 특이하면 '흩어진 글자' 방식으로 다시
        found = [l for l in lines(img_bgr, psm=11) if _is_word(l["text"])]
    cand = [l for l in found if l["top"] < h * 0.4] or found   # 표지처럼 가운데 제목도 허용
    if not cand:
        return ""
    # 글자 높이가 클수록, 진짜 글자가 많을수록 제목다움 (그림 조각이 'Ses'처럼 읽히는 것 방지)
    best = max(cand, key=lambda l: l["height"] * min(1.0, _letters(l["text"]) / 6))
    # 그 줄만 (좌우 여백 조금) 잘라 2배 확대 후 다시 읽기
    pad = int(best["height"] * 0.5)
    y0, y1 = max(0, best["top"] - pad), min(h, best["top"] + best["height"] + pad)
    x0, x1 = max(0, best["left"] - pad), min(w, best["left"] + best["width"] + pad)
    band = cv2.resize(img_bgr[y0:y1, x0:x1], None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    again = _tidy(pytesseract.image_to_string(cv2.cvtColor(band, cv2.COLOR_BGR2GRAY),
                                              lang=LANG, config=EXTRA + "--psm 7"))
    return fix_tail(again if _is_word(again) else _tidy(best["text"]))


def fix_tail(s):
    """제목 끝 번호 '1'을 '!'·'l'·'I'로 잘못 읽는 경우 바로잡기 (…변화! → …변화1)."""
    return re.sub(r"(?<=[가-힣])\s?[!lI|]$", "1", s)


def _tidy(s):
    """앞뒤의 기호 찌꺼기(밑줄·물결 등) 제거."""
    s = re.sub(r"^[^0-9A-Za-z가-힣(\[]+|[^0-9A-Za-z가-힣)\]!?.]+$", "", _clean(s))
    return re.sub(r"\s+[^\s0-9A-Za-z가-힣]{1,3}$", "", s)          # 끝에 떨어진 기호 ('변화4 .')


def read_all(img_bgr):
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    text = _clean(pytesseract.image_to_string(gray, lang=LANG, config=EXTRA + "--psm 3"))
    if len(text) < 5:
        text = _clean(pytesseract.image_to_string(gray, lang=LANG, config=EXTRA + "--psm 11"))
    return text
