"""색인: 슬라이드 글자(OCR)·PDF 글자·자막을 검색하기 좋게 미리 정리한다 (SQLite FTS5 + Kiwi).
'이 단어는 몇 분 몇 초에, 어디(슬라이드/PDF/음성)에서 나온다'를 저장한다."""
import sqlite3

from textproc import tokens


def build_entries(segments, page_texts, subs):
    """segments: run.py의 구간 목록, page_texts: 쪽별 PDF 글자, subs: 배정된 자막."""
    entries = []
    for i, s in enumerate(segments):
        if s.get("ocr_text"):
            entries.append({"t": s["start"], "seg": i, "src": "슬라이드", "text": s["ocr_text"]})
        if s.get("page") and page_texts:
            entries.append({"t": s["start"], "seg": i, "src": "PDF",
                            "text": page_texts[s["page"] - 1], "page": s["page"]})
    for x in subs or []:
        entries.append({"t": x["start"], "seg": x["seg"], "src": "음성", "text": x["text"]})
    for e in entries:
        e["tok"] = " ".join(tokens(e["text"]))
    return entries


def build_db(entries, path):
    con = sqlite3.connect(path)
    con.execute("DROP TABLE IF EXISTS idx")
    con.execute("CREATE VIRTUAL TABLE idx USING fts5(tok, flat UNINDEXED, text UNINDEXED, "
                "src UNINDEXED, t UNINDEXED, seg UNINDEXED)")
    con.executemany("INSERT INTO idx VALUES (?,?,?,?,?,?)",
                    [(e["tok"], _flat(e["text"]), e["text"], e["src"], e["t"], e["seg"])
                     for e in entries])
    con.commit()
    return con


def _flat(s):
    return "".join((s or "").lower().split())


def search(con, query, limit=50):
    """검색어도 같은 방식으로 쪼갠 뒤, 모든 단어가 들어 있는 항목을 시간순으로.
    1) 형태소 단어 색인(FTS5)으로 찾고, 2) 형태소 분석이 놓친 경우(모르는 단어에 조사가
    붙어 한 덩어리가 된 경우 등)를 위해 띄어쓰기를 뺀 원문에서 글자 포함 여부로도 찾는다."""
    words = tokens(query)
    if not words:
        return []
    q = " AND ".join('"' + w.replace('"', "") + '"' for w in words)
    rows = con.execute("SELECT rowid, src, t, seg, text FROM idx WHERE idx MATCH ?", (q,)).fetchall()
    cond = " AND ".join("flat LIKE ?" for _ in words)
    rows += con.execute(f"SELECT rowid, src, t, seg, text FROM idx WHERE {cond}",
                        [f"%{w}%" for w in words]).fetchall()
    seen, out = set(), []
    for rid, a, b, c, d in sorted(rows, key=lambda r: r[2]):
        if rid not in seen:
            seen.add(rid)
            out.append({"src": a, "t": b, "seg": c, "text": d})
    return out[:limit]
