"""트리: 구조 처리 뼈대 + 구간 시작점 + 페이지 매칭 쪽 번호 → 최종 목차 데이터."""


def _walk(nodes):
    for n in nodes:
        yield n
        yield from _walk(n.get("children", []))


def build_tree(outline, segments):
    """segments: [{"start","end","page","ocr_title"}]. 각 구간은 '이번 시작점 ~ 다음 시작점'.
    한 항목이 여러 구간을 가질 수 있다 (교수님이 앞 슬라이드로 돌아간 경우)."""
    by_page = {}
    for n in _walk(outline):
        n.pop("base", None)
        if n.get("pdf_page"):
            for p in [n["pdf_page"]] + n.get("more_pages", []):
                by_page[p] = n
            n["segments"] = []
    unmatched = []
    for s in segments:
        node = by_page.get(s["page"])
        if node is None and unmatched and unmatched[-1]["title"] == (s["ocr_title"] or "(제목 없음)"):
            unmatched[-1]["segments"].append([s["start"], s["end"]])
            continue
        if node is None:
            unmatched.append({"title": s["ocr_title"] or "(제목 없음)", "level": 1,
                              "pdf_page": None, "segments": [[s["start"], s["end"]]],
                              "note": "PDF 쪽 미확정 — OCR 제목 사용"})
        else:
            node["segments"].append([s["start"], s["end"]])
    # 묶음 항목(중제목 등)은 자식 구간의 처음~끝을 요약해서 갖는다
    for n in _walk(outline):
        if n.get("children"):
            segs = [x for c in _walk(n["children"]) for x in c.get("segments", [])]
            if segs:
                n["span"] = [min(a for a, _ in segs), max(b for _, b in segs)]
    return outline + unmatched
