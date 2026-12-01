"""서버 (FastAPI): 화면과 분석을 잇는 통로.

- 영상과 교안을 함께 받아 저장한 뒤, '둘 다 다 올라왔을 때만' 작업으로 등록한다.
- 작업 번호를 바로 돌려주고 기다리지 않는다. 분석은 일꾼(worker.py)이 뒤에서 한다.
- 진행 상황, 시청 화면, 영상 전송(원하는 위치부터 재생할 수 있게 Range 지원)을 제공한다.
"""
import os
import shutil

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

import jobs

app = FastAPI(title="SlideCut")

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
CHUNK = 1024 * 1024


def _video_ok(path):
    """올린 영상을 실제로 열어 한 장면이라도 읽히는지 확인 (깨진 파일은 바로 알려주기)."""
    import cv2
    cap = cv2.VideoCapture(path)
    ok = cap.isOpened() and cap.read()[0]
    cap.release()
    return bool(ok)


def _save(upload: UploadFile, path):
    with open(path, "wb") as f:
        while True:
            b = upload.file.read(CHUNK)
            if not b:
                break
            f.write(b)


@app.post("/api/jobs")
def create_job(video: UploadFile = File(...),
               pdf: UploadFile | None = File(None),
               stt: UploadFile | None = File(None),
               title: str = Form(""), course: str = Form(""), week: str = Form(""),
               no_pdf: bool = Form(False)):
    vext = os.path.splitext(video.filename or "")[1].lower()
    if vext not in VIDEO_EXT:
        raise HTTPException(400, f"영상 파일이 아니에요 ({video.filename}). mp4, mov, mkv, webm 등을 올려주세요.")
    has_pdf = pdf is not None and (pdf.filename or "")
    if not has_pdf and not no_pdf:
        raise HTTPException(400, "교안 PDF도 함께 올려주세요. 교안이 없는 강의라면 '교안 없이 분석'을 선택하세요.")
    if has_pdf and not pdf.filename.lower().endswith(".pdf"):
        raise HTTPException(400, f"교안은 PDF 파일이어야 해요 ({pdf.filename}).")

    job_id = jobs.new_id()
    d = jobs.job_dir(job_id)
    os.makedirs(d, exist_ok=True)
    try:
        _save(video, os.path.join(d, "video" + vext))
        pdf_name = stt_name = None
        if has_pdf:
            pdf_name = "lecture.pdf"
            _save(pdf, os.path.join(d, pdf_name))
            with open(os.path.join(d, pdf_name), "rb") as f:
                if f.read(5) != b"%PDF-":
                    raise HTTPException(400, "교안 파일이 올바른 PDF가 아니에요.")
        if stt is not None and stt.filename:
            stt_name = "subtitles.stt.json"
            _save(stt, os.path.join(d, stt_name))
        if not _video_ok(os.path.join(d, "video" + vext)):
            raise HTTPException(400, "영상 파일을 열 수 없어요. 파일이 손상되었거나 지원하지 않는 형식이에요.")
    except Exception:
        shutil.rmtree(d, ignore_errors=True)       # 다 올라오지 않았으면 작업을 만들지 않음
        raise
    title = title.strip() or os.path.splitext(video.filename)[0]
    jobs.create(job_id, title, course.strip(), week.strip(), "video" + vext, pdf_name, stt_name)
    return {"id": job_id}


@app.get("/api/jobs")
def list_jobs():
    return jobs.all_jobs()


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    j = jobs.get(job_id)
    if not j:
        raise HTTPException(404, "없는 작업이에요.")
    return j


@app.post("/api/jobs/{job_id}/retry")
def retry(job_id: str):
    j = jobs.get(job_id)
    if not j:
        raise HTTPException(404, "없는 작업이에요.")
    if j["status"] != "failed":
        raise HTTPException(400, "실패한 작업만 다시 시도할 수 있어요.")
    jobs.update(job_id, status="queued", stage="대기 중 (다시 시도)", progress=0, error=None)
    return {"ok": True}


@app.delete("/api/jobs/{job_id}")
def delete(job_id: str):
    j = jobs.get(job_id)
    if not j:
        raise HTTPException(404, "없는 작업이에요.")
    if j["status"] == "running":
        raise HTTPException(400, "분석 중인 작업은 지울 수 없어요.")
    shutil.rmtree(jobs.job_dir(job_id), ignore_errors=True)
    with jobs.connect() as con:
        con.execute("DELETE FROM jobs WHERE id=?", (job_id,))
    return {"ok": True}


def _done(job_id):
    j = jobs.get(job_id)
    if not j:
        raise HTTPException(404, "없는 작업이에요.")
    if j["status"] != "done":
        raise HTTPException(409, "아직 분석이 끝나지 않았어요.")
    return j


@app.get("/jobs/{job_id}/view", response_class=HTMLResponse)
def view(job_id: str):
    _done(job_id)
    return FileResponse(os.path.join(jobs.job_dir(job_id), "out", "viewer.html"), media_type="text/html")


@app.get("/jobs/{job_id}/video")
def video_file(job_id: str):
    j = jobs.get(job_id)
    if not j:
        raise HTTPException(404, "없는 작업이에요.")
    return FileResponse(os.path.join(jobs.job_dir(job_id), j["video"]))   # Range 요청 지원


@app.get("/jobs/{job_id}/tree.json")
def tree(job_id: str):
    _done(job_id)
    return FileResponse(os.path.join(jobs.job_dir(job_id), "out", "tree.json"))


@app.get("/", response_class=HTMLResponse)
def home():
    return HOME


HOME = r"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SlideCut</title>
<style>
:root{color-scheme:light dark;--bg:light-dark(#fff,#10191e);--ink:light-dark(#121212,#e9eef1);--mute:light-dark(#5b6168,#9fb0ba);
--rule:light-dark(#d9dee2,#24343d);--panel:light-dark(#eef3f6,#172630);--slate:light-dark(#2e6f8e,#6fb3d3);--red:light-dark(#c4100a,#ff6a60);--ok:light-dark(#1d7a46,#6fd39b)}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,"Noto Sans KR",sans-serif}
header{padding:16px 20px;border-bottom:3px solid var(--ink)}h1{margin:0;font-size:22px}header p{margin:4px 0 0;color:var(--mute);font-size:14px}
main{display:grid;grid-template-columns:minmax(0,380px) minmax(0,1fr);gap:24px;padding:20px;max-width:1200px}
@media(max-width:820px){main{grid-template-columns:minmax(0,1fr)}}
h2{font-size:16px;margin:0 0 12px}form{display:grid;gap:12px;border:1px solid var(--rule);padding:16px}
label{display:grid;gap:4px;font-size:14px;font-weight:600}label small{font-weight:400;color:var(--mute)}
input[type=text]{min-height:40px;padding:6px 10px;border:1px solid var(--rule);background:var(--bg);color:var(--ink);font:inherit}
input[type=file]{font:inherit;font-size:13px;padding:8px;border:1px dashed var(--rule);background:var(--panel);color:var(--ink)}
.row{display:grid;grid-template-columns:1fr 1fr;gap:8px}.chk{display:flex;gap:8px;align-items:center;font-weight:400}
button{min-height:44px;padding:0 16px;border:1px solid var(--ink);background:var(--ink);color:var(--bg);font:inherit;font-weight:700;cursor:pointer}
button:disabled{opacity:.5;cursor:default}button.ghost{background:transparent;color:var(--ink);min-height:36px;font-weight:600}
button:focus-visible,a:focus-visible,input:focus-visible{outline:3px solid var(--slate);outline-offset:2px}
.bar{height:8px;background:var(--panel);border:1px solid var(--rule)}.bar i{display:block;height:100%;width:0;background:var(--slate);transition:width .3s}
#msg{font-size:14px;min-height:1.5em}#msg.err{color:var(--red)}
.job{border-top:1px solid var(--rule);padding:12px 0;display:grid;gap:6px}.job:first-child{border-top:0}
.job .top{display:flex;justify-content:space-between;gap:12px;align-items:baseline;flex-wrap:wrap}.job b{font-size:15px}
.meta{font-size:13px;color:var(--mute)}.st{font-size:13px;font-weight:700}.st.done{color:var(--ok)}.st.failed{color:var(--red)}
.acts{display:flex;gap:8px;flex-wrap:wrap}.acts a{display:inline-flex;align-items:center;min-height:36px;padding:0 14px;border:1px solid var(--ink);color:inherit;text-decoration:none;font-weight:700}
.err{font-size:13px;color:var(--red);overflow-wrap:anywhere}.empty{color:var(--mute);font-size:14px}
</style></head><body>
<header><h1>SlideCut</h1><p>강의 영상과 교안 PDF를 올리면 목차를 자동으로 만들어요. 분석은 뒤에서 진행되니 브라우저를 닫아도 돼요.</p></header>
<main>
<section><h2>강의 올리기</h2>
<form id="f">
 <label>강의 영상 <small>mp4, mov, mkv, webm</small><input type="file" name="video" accept="video/*" required></label>
 <label>교안 PDF <small>영상과 같은 강의의 교안</small><input type="file" name="pdf" accept="application/pdf,.pdf"></label>
 <label class="chk"><input type="checkbox" name="no_pdf" value="true"> 교안 없이 분석 (영상에서 슬라이드를 뽑아 대신 써요)</label>
 <label>제목 <small>비우면 영상 파일 이름</small><input type="text" name="title"></label>
 <div class="row"><label>과목<input type="text" name="course"></label><label>주차<input type="text" name="week" placeholder="예: 3주차"></label></div>
 <label>자막 JSON <small>선택 · stt.py로 만든 파일</small><input type="file" name="stt" accept=".json,application/json"></label>
 <button id="go" type="submit">올리고 분석 시작</button>
 <div class="bar" aria-hidden="true"><i id="up"></i></div>
 <div id="msg" role="status" aria-live="polite"></div>
</form></section>
<section><h2>내 강의</h2><div id="list" aria-live="polite"></div></section>
</main>
<script>
const f=document.getElementById('f'),msg=document.getElementById('msg'),up=document.getElementById('up'),go=document.getElementById('go');
const say=(t,err)=>{msg.textContent=t;msg.className=err?'err':''};
const noPdf=f.no_pdf,pdfIn=f.pdf;
noPdf.onchange=()=>{pdfIn.disabled=noPdf.checked;if(noPdf.checked)pdfIn.value=''};
f.onsubmit=e=>{e.preventDefault();
 if(!f.video.files.length)return say('강의 영상을 골라주세요.',true);
 if(!noPdf.checked&&!pdfIn.files.length)return say("교안 PDF도 골라주세요. 교안이 없다면 '교안 없이 분석'을 체크하세요.",true);
 const fd=new FormData(f);if(!noPdf.checked)fd.delete('no_pdf');if(!f.stt.files.length)fd.delete('stt');if(noPdf.checked)fd.delete('pdf');
 const x=new XMLHttpRequest();x.open('POST','/api/jobs');go.disabled=true;
 x.upload.onprogress=ev=>{if(ev.lengthComputable){const p=Math.round(ev.loaded/ev.total*100);up.style.width=p+'%';say(`올리는 중 ${p}% (영상과 교안이 모두 올라가면 분석이 시작돼요)`)}};
 x.onload=()=>{go.disabled=false;let r={};try{r=JSON.parse(x.responseText)}catch(_){}
  if(x.status===200){say('다 올라갔어요. 분석을 시작했어요.');f.reset();pdfIn.disabled=false;up.style.width='0';load()}
  else say(r.detail||'올리지 못했어요.',true)};
 x.onerror=()=>{go.disabled=false;say('연결이 끊겼어요. 다시 시도해주세요.',true)};
 x.send(fd)};
const esc=s=>(s??'').toString().replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const ST={queued:'대기 중',running:'분석 중',done:'완료',failed:'실패'};
async function load(){let js=[];try{js=await (await fetch('/api/jobs')).json()}catch(_){return}
 const L=document.getElementById('list');
 if(!js.length){L.innerHTML='<p class="empty">아직 올린 강의가 없어요.</p>';return}
 L.innerHTML=js.map(j=>`<div class="job"><div class="top"><b>${esc(j.title)}</b><span class="st ${j.status}">${ST[j.status]||j.status}</span></div>
  <div class="meta">${[j.course,j.week].filter(Boolean).map(esc).join(' · ')}${j.course||j.week?' · ':''}${j.pdf?'영상 + 교안':'영상만'} · ${new Date(j.created*1000).toLocaleString('ko-KR')}</div>
  ${j.status==='running'||j.status==='queued'?`<div class="meta">${esc(j.stage)} ${j.progress}%</div><div class="bar"><i style="width:${j.progress}%"></i></div>`:''}
  ${j.status==='failed'?`<div class="err">${esc(j.error)}</div>`:''}
  <div class="acts">${j.status==='done'?`<a href="/jobs/${j.id}/view">목차·검색 보기</a>`:''}
  ${j.status==='failed'?`<button class="ghost" onclick="retry('${j.id}')">다시 시도</button>`:''}
  ${j.status!=='running'?`<button class="ghost" onclick="del('${j.id}')">지우기</button>`:''}</div></div>`).join('')}
async function retry(id){await fetch(`/api/jobs/${id}/retry`,{method:'POST'});load()}
async function del(id){if(!confirm('이 강의와 분석 결과를 지울까요?'))return;await fetch(`/api/jobs/${id}`,{method:'DELETE'});load()}
load();setInterval(load,2000);
</script></body></html>"""
