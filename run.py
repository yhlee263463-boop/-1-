"""SlideCut 실행
  python run.py 강의.mp4 교안.pdf [출력폴더] [--stt 강의.stt.json]
  python run.py 강의.mp4 --out 출력폴더            (교안 PDF가 없는 강의)
"""
import csv
import json
import os
import re
import time
from collections import Counter

import cv2
import pymupdf

from assign import assign
from frame import FrameReader
from index import build_db, build_entries, search
from match import align, match_segment, render_pages
from ocr import read_all, read_title
from segment import calibrate
from structure import build_outline, group_pages
from tree import build_tree
import viewer


def log(msg):
    print(msg, flush=True)


def vote_title(titles):
    titles = [t for t in titles if t]
    if not titles:
        return ""
    common = Counter(titles).most_common()
    if common[0][1] > 1:
        return common[0][0]
    return max(titles, key=len)   # 모두 다르면 가장 긴 것 (덜 잘린 것)


def _numbers_differ(a, b):
    """제목 끝 번호가 서로 다르면(…변화3 / …변화5) 다른 슬라이드."""
    na, nb = re.search(r"(\d+)\D{0,3}$", a or ""), re.search(r"(\d+)\D{0,3}$", b or "")
    return bool(na and nb and na.group(1) != nb.group(1))


def make_slides_pdf(images_bgr, path):
    """슬라이드 모음: PDF가 없는 강의에서 구간 대표 장면을 모아 PDF로."""
    doc = pymupdf.open()
    for img in images_bgr:
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
        h, w = img.shape[:2]
        page = doc.new_page(width=720, height=720 * h / w)
        page.insert_image(page.rect, stream=buf.tobytes())
    doc.save(path)


def main(video, pdf=None, out="out", stt=None, sequential=None, progress=None, video_url=None, title=None):
    """progress(단계 이름, 0~100): 작업 관리(일꾼)가 진행률을 기록할 때 씀."""
    t0 = time.time()
    progress = progress or (lambda *_: None)
    progress("프레임 추출", 2)
    os.makedirs(os.path.join(out, "slides"), exist_ok=True)
    log("[프레임 추출]")
    reader = FrameReader(video, log=log, sequential=sequential)
    log(f"  {reader.duration/60:.1f}분 영상, 슬라이드 영역 {reader.crop}")
    try:
        return _run(reader, video, pdf, out, stt, t0, progress, video_url, title)
    finally:
        reader.close()


def _run(reader, video, pdf, out, stt, t0, progress, video_url, lecture_title):
    if pdf:
        align(reader, pdf, log=log)
    ratio = reader.find_busy_area()
    if reader.ignore is not None:
        log(f"  계속 바뀌는 영역(얼굴 화면·동영상 등) {ratio*100:.1f}%를 비교에서 제외")

    progress("구간 처리", 8)
    log("[구간 처리] 기준값 자동 보정 + 전환 검출")
    reads0 = reader.reads
    th, starts, history = calibrate(reader, log=log)
    ends = starts[1:] + [round(reader.duration, 2)]
    if reader.seq is None:
        log(f"  → 기준값 {th:.4f}, 구간 {len(starts)}개, 영상에서 꺼낸 장면 {reader.reads - reads0}개 "
            f"(0.5초마다 전부 보면 {int(reader.duration*2)}개)")
    else:
        log(f"  → 기준값 {th:.4f}, 구간 {len(starts)}개 (미리 읽어 둔 장면 중 {len(reader.touched)}개만 비교에 사용)")

    outline, infos, page_imgs, page_texts, page_titles, pinfo = [], [], [], [], [], {}
    progress("구조 처리", 35)
    if pdf:
        log("[구조 처리] PDF 제목 정리")
        outline, infos, pinfo = build_outline(pdf)
        log(f"  {len(infos)}쪽, 책갈피 {'있음' if pinfo['toc'] else '없음'}, OCR로 읽은 쪽 {pinfo['ocr_pages']}개")
        page_imgs = render_pages(pdf, reader.small)
        page_texts = [t + " " + " ".join(b) for t, b, _ in infos]
        page_titles = [t for t, _, _ in infos]

    log("[OCR · 페이지 매칭] 구간별 대표 장면")
    segments, prev, cleans = [], None, []
    for i, (s, e) in enumerate(zip(starts, ends), start=1):
        progress("OCR·페이지 매칭", 40 + int(50 * (i - 1) / len(starts)))
        length = e - s
        picks = [s + min(2.0, length * 0.3), s + length * 0.5, max(s, e - 1.0)]
        title = vote_title([read_title(reader.full(t)) for t in picks])
        clean = reader.full(picks[0])                      # 필기 적은 앞쪽 장면
        inked = reader.full(picks[-1])                     # 필기가 다 된 끝 장면
        cleans.append(clean)
        cv2.imwrite(os.path.join(out, "slides", f"seg{i:02d}.jpg"), clean, [cv2.IMWRITE_JPEG_QUALITY, 85])
        cv2.imwrite(os.path.join(out, "slides", f"seg{i:02d}_ink.jpg"), inked, [cv2.IMWRITE_JPEG_QUALITY, 85])
        th_w = 240
        cv2.imwrite(os.path.join(out, "slides", f"seg{i:02d}_thumb.jpg"),
                    cv2.resize(clean, (th_w, int(th_w * clean.shape[0] / clean.shape[1])),
                               interpolation=cv2.INTER_AREA))
        ocr_text = read_all(clean)
        m = None
        if pdf:
            m = match_segment(reader.get(picks[0]), ocr_text, page_imgs, page_texts, prev,
                              ocr_title=title, page_titles=page_titles, ignore=reader.ignore)
            prev = m["page"] or prev
        segments.append({"no": i, "start": s, "end": e, "ocr_title": title, "ocr_text": ocr_text,
                         "page": m["page"] if m else None, "match": m, "_pick": picks[0]})
        log(f"  {i:2d}. {s:7.1f}~{e:7.1f}초  쪽 {segments[-1]['page']}  OCR 제목: {title}")

    pages_pdf = pdf
    if not pdf:
        log("[슬라이드 모음] PDF가 없어서 영상에서 뽑은 슬라이드로 대신 만들어요")
        reps = []                     # 서로 다른 슬라이드 (앞으로 돌아간 슬라이드는 같은 쪽)
        for s in segments:
            img = reader.get(s["_pick"])
            # 같은 슬라이드 판단은 전환 기준값보다 훨씬 엄격하게 (비슷하게 생긴 다른 슬라이드 구분)
            same = next((k for k, r in enumerate(reps)
                         if reader.diff(img, r["img"]) <= th / 4
                         and not _numbers_differ(s["ocr_title"], r["seg"]["ocr_title"])), None)
            if same is None:
                reps.append({"img": img, "seg": s})
                same = len(reps) - 1
            s["page"] = same + 1
        pages_pdf = os.path.join(out, "slides.pdf")
        make_slides_pdf([cleans[r["seg"]["no"] - 1] for r in reps], pages_pdf)
        infos = [(r["seg"]["ocr_title"], [], 0) for r in reps]
        outline = group_pages(infos, dividers=[False] * len(infos), noisy=True)
        page_texts = [r["seg"]["ocr_text"] for r in reps]
        log(f"  서로 다른 슬라이드 {len(reps)}장 → {pages_pdf}")

    progress("자막·색인", 92)
    subs = []
    # TODO(음성 인식 담당): stt가 없으면 여기서 stt.transcribe(video, terms=...)를 불러 자막을 직접 만들기.
    #   - 모델: models/faster-whisper-<크기>/ (install_extras.py --stt-model small)
    #   - 용어 힌트: segments의 ocr_text / page_texts에서 영어·전문용어를 뽑아 terms로
    #   - 진행률: transcribe(on_progress=...)를 progress("음성 인식", 40~90)에 연결 (가장 오래 걸리는 단계)
    #   - 결과를 out/에 저장해 두고, 다시 분석할 때 재사용
    #   자세한 내용: HANDOFF.md
    if stt:
        log("[자막 배정] 이진 탐색으로 문장 → 구간")
        raw = json.load(open(stt, encoding="utf-8"))["segments"]
        slide_texts = [(page_texts[s["page"] - 1] if s["page"] else "") + " " + s["ocr_text"]
                       for s in segments]
        subs = assign(raw, starts, slide_texts)
        log(f"  문장 {len(subs)}개 배정, 경계 근처에서 옮긴 문장 {sum(x['moved'] for x in subs)}개")
        with open(os.path.join(out, "subtitles.json"), "w", encoding="utf-8") as f:
            json.dump(subs, f, ensure_ascii=False, indent=1)

    log("[색인] 슬라이드·PDF·음성 글자 → SQLite FTS5")
    entries = build_entries(segments, page_texts if pdf else [], subs)
    con = build_db(entries, os.path.join(out, "index.db"))
    with open(os.path.join(out, "index.json"), "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False)
    log(f"  색인 항목 {len(entries)}개")

    for s in segments:
        s.pop("_pick", None)
    tree = build_tree(outline, segments)
    result = {"title": lecture_title or os.path.splitext(os.path.basename(video))[0], "video": os.path.basename(video), "pdf": os.path.basename(pdf) if pdf else None,
              "pages_from": "pdf" if pdf else "video", "duration": round(reader.duration, 2),
              "threshold": round(th, 5), "slide_area": [int(v) for v in reader.crop],
              "ignored_area_ratio": round(float(reader.ignore.mean()), 4) if reader.ignore is not None else 0,
              "calibration": [{"threshold": round(a, 5), "transitions": b, "per_min": round(c, 2)}
                              for a, b, c in history],
              "has_subtitles": bool(subs), "tree": tree}
    with open(os.path.join(out, "tree.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    with open(os.path.join(out, "segments.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["구간", "시작(초)", "끝(초)", "시작", "쪽", "OCR 제목", "그림비교 1등 쪽", "글자비교 1등 쪽"])
        for s in segments:
            mm = s["match"] or {}
            w.writerow([s["no"], s["start"], s["end"], f"{int(s['start']//60)}:{int(s['start']%60):02d}",
                        s["page"], s["ocr_title"], mm.get("by_image"), mm.get("by_text")])
    viewer.main(out, pages_pdf, video_url=video_url)
    progress("완료", 100)
    log(f"완료: {time.time()-t0:.0f}초 → {out}/ (tree.json, segments.csv, viewer.html, slides/)")
    return result


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video")
    p.add_argument("pdf", nargs="?", help="교안 PDF (없으면 영상에서 슬라이드 모음을 만들어 씀)")
    p.add_argument("out_pos", nargs="?", help=argparse.SUPPRESS)
    p.add_argument("--out", default=None, help="출력 폴더 (기본: out)")
    p.add_argument("--stt", help="stt.py가 만든 자막 JSON (있으면 자막 배정·음성 검색까지)")
    p.add_argument("--sequential", action="store_true",
                   help="건너뛰기 대신 처음부터 순서대로 읽기 (보통은 자동으로 판단)")
    a = p.parse_args()
    main(a.video, a.pdf, a.out or a.out_pos or "out", a.stt, True if a.sequential else None)
