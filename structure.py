"""구조 처리: 쪽마다 제목을 정하고 대·중·소 제목으로 묶는다.

- PDF 글자가 있으면 글자 크기·위치로, 스캔 PDF(글자 없음)면 OCR로 읽는다.
- PDF 책갈피(목차)가 있으면 그대로 대·중제목으로 쓴다.
- 없으면 'Chapter·Part·1장' 같은 구분 페이지나 제목만 있는 쪽을 대제목으로 본다.
- 이어지는 쪽의 제목이 같거나 끝 번호만 다르면(…변화1, …변화2) 하나로 묶는다.
- PDF가 없는 강의는 영상에서 뽑은 슬라이드의 OCR 제목으로 같은 일을 한다(group_pages).
"""
import re

import cv2
import numpy as np
import pymupdf

from ocr import lines as ocr_lines
from ocr import read_title as ocr_title


def _span_text(span):
    """글자 사이 간격이 넓으면 띄어쓰기로 복원 (공백 문자가 빠진 PDF 대비)."""
    ch = span["chars"]
    out = ""
    for i, c in enumerate(ch):
        if i and c["bbox"][0] - ch[i - 1]["bbox"][2] > span["size"] * 0.25 and c["c"] != " ":
            out += " "
        out += c["c"]
    return re.sub(r"\s+", " ", out).strip()


def _ocr_page(page):
    """스캔 PDF: 쪽을 그림으로 바꿔 OCR. 글자 높이를 '글자 크기'로 쓴다."""
    pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2))
    img = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n)[..., :3]
    img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    title = ocr_title(img)
    body = [(float(l["height"]), l["top"] / pix.h, l["left"] / pix.w, l["text"])
            for l in ocr_lines(img) if len(l["text"]) > 1]
    big = max([b[0] for b in body] + [10.0])
    # 제목 줄은 크기를 가장 크게 표시해 page_info가 제목으로 고르게 한다
    return [(big * 1.5, 0.0, 0.0, title)] * bool(title) + \
           [b for b in body if title.replace(" ", "")[:6] not in b[3].replace(" ", "")]


def read_pages(pdf_path):
    """페이지마다 [(글자 크기, y, x, 텍스트)] 목록. 반환: doc, pages, ocr_used(쪽 수)"""
    doc = pymupdf.open(pdf_path)
    pages, ocr_used = [], 0
    for p in doc:
        spans = []
        for b in p.get_text("rawdict")["blocks"]:
            for line in b.get("lines", []):
                for s in line["spans"]:
                    t = _span_text(s)
                    if t:
                        spans.append((round(s["size"], 1), s["bbox"][1] / p.rect.height,
                                      s["bbox"][0] / p.rect.width, t))
        if len("".join(s[3] for s in spans)) < 3:
            spans = _ocr_page(p)
            ocr_used += 1
        pages.append(spans)
    return doc, pages, ocr_used


def page_info(spans):
    """위쪽에서 가장 큰 글자 = 페이지 제목. 나머지는 위→아래 순서의 본문 줄.
    반환: (제목, 본문 줄 목록, 제목 글자 크기)"""
    if not spans:
        return "", [], 0
    top = [s for s in spans if s[1] < 0.35] or spans
    big = max(s[0] for s in top)
    tline = [s for s in top if s[0] >= big * 0.9]
    title = " ".join(s[3] for s in sorted(tline, key=lambda s: (round(s[1], 2), s[2])))
    body = [s[3] for s in sorted(spans, key=lambda s: (round(s[1], 2), s[2])) if s not in tline]
    return title, body, big


CHAPTER = re.compile(r"^(chapter|chap\.?|part|lecture|week|section|unit|\d+\s*(장|주차|강)|제\s*\d+\s*(장|강|절))",
                     re.I)
NUMBERED = re.compile(r"^\d+(\.\d+)*\s*[.)]?\s+\S")
NUM_END = re.compile(r"\s*(\(?\d+\)?|[-–]\s*\d+|\d+\s*/\s*\d+)$")


def _base(title):
    return NUM_END.sub("", title).strip()


def _similar(a, b, threshold=88):
    from rapidfuzz import fuzz
    return fuzz.ratio(a.replace(" ", ""), b.replace(" ", "")) >= threshold


def is_divider(title, body, size, max_size):
    """구분 페이지: 'Chapter 3', '2장', '1. 소개' 같은 제목이거나, 본문이 거의 없고 제목 글자가 큼."""
    text = len(" ".join(body))
    if text >= 60:
        return False
    if CHAPTER.match(title):
        return True
    if NUMBERED.match(title) and text < 20 and size >= max_size * 0.95:
        return True
    return size >= max_size * 1.1 and len(title) > 1


def group_pages(infos, dividers=None, noisy=False):
    """infos: [(제목, 본문, 크기)] (쪽 순서). 반환: 목차 뼈대 (pdf_page는 1부터).
    noisy=True(OCR로 읽은 제목): 글자가 몇 개 틀려도 같은 제목으로 묶고, 본문은 제목에 붙이지 않음."""
    threshold = 78 if noisy else 88
    max_size = max((x[2] for x in infos), default=0)
    if dividers is None:
        dividers = [is_divider(t, b, s, max_size) for t, b, s in infos]
    outline, chapter = [], None
    for i, ((title, body, size), div) in enumerate(zip(infos, dividers), start=1):
        title = title or f"{i}쪽"
        if div:
            chapter = {"title": title, "level": 1, "pdf_page": i, "children": []}
            outline.append(chapter)
            continue
        parent = chapter["children"] if chapter else outline
        base = _base(title)
        last = parent[-1] if parent else None
        if last is not None and last.get("_base") and _similar(last["_base"], base, threshold):
            group = last
        else:
            group = {"title": base or title, "_base": base, "level": 2 if chapter else 1, "children": []}
            parent.append(group)
        detail = "" if noisy else " ".join(b for b in body[:2] if len(b) < 60 and not re.match(r"^실행의 ?흐름", b))
        num = re.search(r"(\d+)\)?$", title)
        label = f"{num.group(1)}. {detail}" if num and detail else (detail or title)
        group["children"].append({"title": label, "page_title": title,
                                  "level": group["level"] + 1, "pdf_page": i})
    if noisy:
        _best_group_titles(outline)
    return _flatten_singles(outline)


def _quality(s):
    """OCR 제목 품질: 한글·영단어·숫자·띄어쓰기가 아닌 기호가 적을수록 좋음."""
    junk = len(re.findall(r"[^0-9A-Za-z가-힣\s.,:()\-]", s)) + len(re.findall(r"\b[A-Z]{2,}\W", s))
    return -junk, len(s)


def _best_group_titles(nodes):
    for n in nodes:
        kids = n.get("children") or []
        if kids and "_base" in n:
            from collections import Counter
            bases = [_base(k["page_title"]) for k in kids]
            cnt = Counter(bases)
            n["title"] = max(bases, key=lambda b: (cnt[b], _quality(b)))   # 가장 많이 나온 것 우선
        _best_group_titles(kids)


def _flatten_singles(nodes):
    """쪽이 하나뿐인 묶음은 묶지 않고 그 쪽 제목으로 바로 둔다."""
    out = []
    for n in nodes:
        n.pop("_base", None)
        kids = n.get("children")
        if kids is not None and "pdf_page" not in n and len(kids) == 1 and not kids[0].get("children"):
            k = kids[0]
            out.append({"title": k["page_title"], "level": n["level"], "pdf_page": k["pdf_page"]})
            continue
        if kids:
            n["children"] = _flatten_singles(kids)
        out.append(n)
    return out


def _from_toc(toc, infos):
    """PDF 책갈피 → 대·중제목. 각 쪽은 그 쪽을 덮는 가장 깊은 책갈피 아래 소제목."""
    n_pages = len(infos)
    marks = [(min(lvl, 2), t.strip(), max(1, min(pg, n_pages))) for lvl, t, pg in toc if pg > 0]
    outline, stack = [], []
    for k, (lvl, t, pg) in enumerate(marks):
        node = {"title": t, "level": lvl, "children": [], "_first": pg}
        while stack and stack[-1]["level"] >= lvl:
            stack.pop()
        (stack[-1]["children"] if stack else outline).append(node)
        stack.append(node)
    # 쪽 → 책갈피 배정 (시작 쪽이 가장 늦은 책갈피)
    flat = []

    def walk(ns):
        for x in ns:
            flat.append(x)
            walk(x["children"])
    walk(outline)
    flat.sort(key=lambda x: (x["_first"], x["level"]))
    for i in range(1, n_pages + 1):
        owner = None
        for x in flat:
            if x["_first"] <= i:
                owner = x
        title = infos[i - 1][0] or f"{i}쪽"
        if owner is None:
            outline.insert(0, {"title": title, "level": 1, "pdf_page": i})
            continue
        if owner["_first"] == i and not owner["children"] and "pdf_page" not in owner:
            owner["pdf_page"] = i          # 책갈피가 가리키는 첫 쪽은 항목 자체
            continue
        kids = owner["children"]
        if kids and kids[-1].get("page_title") and _similar(_base(kids[-1]["page_title"]), _base(title)) \
                and "pdf_page" in kids[-1] and not kids[-1].get("more"):
            kids[-1].setdefault("more_pages", []).append(i)
            kids[-1]["title"] = _base(kids[-1]["page_title"]) or kids[-1]["title"]
            continue
        kids.append({"title": title, "page_title": title, "level": owner["level"] + 1, "pdf_page": i})

    def first(x):
        pages = [x.get("pdf_page") or 10**9] + [first(c) for c in x.get("children", [])]
        return min(pages)

    def order(ns):
        ns.sort(key=first)
        for x in ns:
            order(x.get("children", []))
    order(outline)

    def clean(ns):
        for x in ns:
            x.pop("_first", None)
            if not x.get("children"):
                x.pop("children", None)
            else:
                clean(x["children"])
    clean(outline)
    return outline


def build_outline(pdf_path):
    """반환: (목차 뼈대, 쪽별 (제목, 본문, 크기), 정보)"""
    doc, pages, ocr_used = read_pages(pdf_path)
    infos = [page_info(s) for s in pages]
    toc = doc.get_toc()
    if toc:
        return _from_toc(toc, infos), infos, {"toc": True, "ocr_pages": ocr_used}
    noisy = ocr_used > len(infos) / 2
    return group_pages(infos, noisy=noisy), infos, {"toc": False, "ocr_pages": ocr_used}
