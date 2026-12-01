"""시청 화면(시연용): tree.json + PDF를 담은 HTML 한 파일을 만든다.
영상은 파일에 넣지 않고, 화면에서 '영상 열기'로 내 컴퓨터의 mp4를 고른다.
사용: python viewer.py 출력폴더 교안.pdf"""
import base64
import json
import os
import sys

import pymupdf

TEMPLATE = r"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SlideCut 시청 화면</title>
<style>
:root{color-scheme:light dark;--bg:light-dark(#fff,#10191e);--ink:light-dark(#121212,#e9eef1);--mute:light-dark(#5b6168,#9fb0ba);
--rule:light-dark(#d9dee2,#24343d);--panel:light-dark(#eef3f6,#172630);--hi:light-dark(#eaf3f7,#14303d);--slate:light-dark(#2e6f8e,#6fb3d3);--red:light-dark(#e3120b,#ff5a4f)}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,"Noto Sans KR",sans-serif}
header{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;padding:12px 18px;border-bottom:3px solid var(--ink)}
header h1{font-size:18px;margin:0}header .meta{color:var(--mute);font-size:13px}
label.btn{display:inline-flex;align-items:center;min-height:40px;padding:0 14px;border:1px solid var(--ink);cursor:pointer;font-weight:600;font-size:14px}
label.btn:focus-within{outline:3px solid var(--slate)}label.btn input{position:absolute;opacity:0;width:1px;height:1px}
main{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr) minmax(260px,.8fr);gap:14px;padding:14px 18px}
@media(max-width:1100px){main{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}#toc{grid-column:1/-1}}
@media(max-width:700px){main{grid-template-columns:minmax(0,1fr)}}
.box{border:1px solid var(--rule)}.cap{font-size:12px;color:var(--mute);padding:6px 10px;border-top:1px solid var(--rule);display:flex;justify-content:space-between;gap:8px}
video{display:block;width:100%;aspect-ratio:16/10;background:#000}
.empty{display:grid;place-items:center;aspect-ratio:16/10;background:var(--panel);color:var(--mute);text-align:center;padding:16px}
#page{display:block;width:100%;background:#fff}
.pnav{display:flex;gap:6px;align-items:center}.pnav button{min-width:40px;min-height:36px;border:1px solid var(--rule);background:var(--bg);color:var(--ink);cursor:pointer}
#toc{max-height:calc(100vh - 110px);overflow:auto}#toc h2{font-size:14px;margin:0;padding:8px 10px;border-bottom:1px solid var(--rule);position:sticky;top:0;background:var(--bg)}
.l1{font-weight:700;padding:8px 10px 4px;font-size:14px}
.item{all:unset;box-sizing:border-box;display:grid;grid-template-columns:1fr auto;gap:2px 8px;width:100%;padding:8px 10px 8px 20px;cursor:pointer;border-left:3px solid transparent}
.item:hover{background:var(--panel)}.item:focus-visible{outline:3px solid var(--slate);outline-offset:-3px}
.item.on{background:var(--hi);border-left-color:var(--slate)}.item .t{font-size:14px}.item .tm{font-size:12px;color:var(--mute);font-variant-numeric:tabular-nums}
.item .pg{grid-column:1/-1;font-size:12px;color:var(--mute)}
#pick{padding:8px 10px;background:var(--panel);font-size:13px;display:none}#pick button{margin:4px 6px 0 0;min-height:32px;border:1px solid var(--rule);background:var(--bg);color:var(--ink);cursor:pointer}
#q{width:100%;min-height:40px;padding:6px 10px;border:1px solid var(--rule);background:var(--bg);color:var(--ink);font:inherit}
.sbox{padding:8px 10px;border-bottom:1px solid var(--rule);position:sticky;top:37px;background:var(--bg)}
.hit{all:unset;box-sizing:border-box;display:block;width:100%;padding:8px 10px;border-top:1px solid var(--rule);cursor:pointer}
.hit:hover{background:var(--panel)}.hit:focus-visible{outline:3px solid var(--slate);outline-offset:-3px}
.hit .w{font-size:12px;color:var(--mute)}.hit .x{font-size:13px;display:block;margin-top:2px}.hit mark{background:color-mix(in srgb,var(--red) 22%,transparent);color:inherit}
.src{display:inline-block;font-size:11px;padding:0 6px;border:1px solid var(--rule);margin-right:6px}
.ghead{font-size:13px;font-weight:700;padding:8px 10px 2px}
#sub{padding:8px 10px;border-top:1px solid var(--rule);min-height:40px;font-size:15px}
.dc{font-size:12px;color:var(--mute);padding:8px 10px;border-top:1px solid var(--rule)}.dc b{color:var(--red)}
</style></head><body>
<header><h1>SlideCut 시청 화면</h1><span class="meta" id="meta"></span>
<label class="btn">영상 열기 (mp4)<input type="file" id="file" accept="video/*"></label></header>
<main>
<section class="box"><div id="vwrap"><div class="empty" id="ph">‘영상 열기’로 강의 영상을 고르세요.<br>영상은 내 컴퓨터에서만 재생되고 어디에도 올라가지 않아요.</div></div>
<div class="cap"><span id="now">현재 구간: -</span><span id="clock">0:00</span></div><div id="sub" aria-live="off"></div></section>
<section class="box"><img id="page" alt="교안 쪽"><div class="cap"><span id="ptitle"></span>
<span class="pnav"><button id="prev" aria-label="이전 쪽">◀</button><span id="pno"></span><button id="next" aria-label="다음 쪽">▶</button></span></div>
<div id="pick" aria-live="polite"></div></section>
<section class="box" id="toc"><h2>목차 · 검색</h2>
<div class="sbox"><input id="q" type="search" placeholder="검색 (예: 지역변수, 스택)" aria-label="강의 내용 검색"></div>
<div id="results" aria-live="polite" hidden></div><div id="list"></div>
<div class="dc"><b>●</b> 재생 중 현재 구간·현재 자막 찾기: 시작 시각 목록에서 반씩 좁혀 찾기(이진 탐색)</div></section>
</main>
<script>
const VIDEO_URL=__VIDEO_URL__;const DATA=__DATA__;const PAGES=__PAGES__;const INDEX=__INDEX__;const SUBS=__SUBS__;
const fmt=s=>{s=Math.max(0,Math.floor(s));return Math.floor(s/60)+':'+String(s%60).padStart(2,'0')};
// 목차 항목 펼치기 → 구간 목록(시간순)
const items=[];const flat=[];
(function walk(ns,parent){for(const n of ns){if(n.children&&n.children.length){flat.push({head:n});
 if(n.segments&&n.segments.length){const it={n,parent};items.push(it);flat.push({item:it})} walk(n.children,n)}else{const it={n,parent};items.push(it);flat.push({item:it})}}})(DATA.tree,null);
const PG=DATA.pages_from==='video'?'슬라이드 ':'교안 ';
const pagesOf=n=>n.pdf_page?[n.pdf_page,...(n.more_pages||[])]:[];
const pageLabel=n=>{const p=pagesOf(n);if(!p.length)return '쪽 미확정';const r=p.length>1?p[0]+'~'+p[p.length-1]:''+p[0];return PG+r+(PG==='교안 '?'쪽':'')};
const segs=[];items.forEach((it,i)=>(it.n.segments||[]).forEach(([a,b])=>segs.push({a,b,i})));segs.sort((x,y)=>x.a-y.a);
const starts=segs.map(s=>s.a);
function lastLE(arr,t){let lo=0,hi=arr.length-1,ans=-1;while(lo<=hi){const mid=(lo+hi)>>1;if(arr[mid]<=t){ans=mid;lo=mid+1}else hi=mid-1}return ans} // 이진 탐색
const findSeg=t=>lastLE(starts,t);
const subStarts=SUBS.map(s=>s.start);const subEl=document.getElementById('sub');
if(!SUBS.length)subEl.textContent='자막 없음 — 강의를 올릴 때 자막 JSON(stt.py로 만든 파일)을 함께 넣으면 여기에 자막이 나와요.',subEl.style.color='var(--mute)',subEl.style.fontSize='12px';
function showSub(t){if(!SUBS.length)return;const k=lastLE(subStarts,t);subEl.textContent=(k>=0&&t<=SUBS[k].end+0.5)?SUBS[k].text:''}
const list=document.getElementById('list');
flat.forEach(f=>{if(f.head){const d=document.createElement('div');d.className='l1';d.textContent=f.head.title;list.append(d);return}
 const it=f.item,n=it.n,b=document.createElement('button');b.className='item';b.type='button';
 const s=n.segments&&n.segments[0];const len=(n.segments||[]).reduce((a,[x,y])=>a+(y-x),0);
 b.innerHTML=`<span class="t"></span><span class="tm">${s?fmt(s[0]):'-'} · ${fmt(len)}</span><span class="pg">${pageLabel(n)}${(n.segments||[]).length>1?' · 구간 '+n.segments.length+'개':''}</span>`;
 b.querySelector('.t').textContent=n.title;b.onclick=()=>{if(s)seek(s[0]);if(n.pdf_page)showPage(n.pdf_page,false)};it.el=b;list.append(b)});
const meta=document.getElementById('meta');meta.textContent=`${DATA.title||DATA.video} · ${fmt(DATA.duration)} · 구간 ${segs.length}개`;
let video=null,curPage=1;
function useVideo(src){if(!video){video=document.createElement('video');video.controls=true;video.preload='metadata';video.ontimeupdate=sync;document.getElementById('vwrap').replaceChildren(video)}video.src=src}
document.getElementById('file').onchange=e=>{const f=e.target.files[0];if(f)useVideo(URL.createObjectURL(f))};
if(VIDEO_URL){useVideo(VIDEO_URL);document.getElementById('file').closest('label').style.display='none';
 const back=document.createElement('a');back.href='/';back.textContent='← 강의 목록';back.style.cssText='font-size:14px;color:inherit';document.querySelector('header').prepend(back)}
function seek(t){if(video){video.currentTime=t+0.05;video.play().catch(()=>{})}else{document.getElementById('clock').textContent=fmt(t)+' (영상을 열면 이동해요)'}}
let last=-2;
function sync(){const t=video.currentTime;document.getElementById('clock').textContent=fmt(t);showSub(t);const k=findSeg(t);if(k===last)return;last=k;
 items.forEach(it=>it.el.classList.remove('on'));if(k<0)return;const it=items[segs[k].i];it.el.classList.add('on');it.el.scrollIntoView({block:'nearest'});
 document.getElementById('now').textContent='현재 구간: '+it.n.title;if(it.n.pdf_page)showPage(it.n.pdf_page,false)}
const img=document.getElementById('page'),pick=document.getElementById('pick');
function showPage(p,fromUser){curPage=p;img.src=PAGES[p-1];document.getElementById('pno').textContent=p+' / '+PAGES.length;
 const own=items.filter(it=>pagesOf(it.n).includes(p));document.getElementById('ptitle').textContent=own.length?own[0].n.title:'';
 if(!fromUser){pick.style.display='none';return}
 const ss=segs.filter(s=>pagesOf(items[s.i].n).includes(p));
 if(ss.length===1){seek(ss[0].a);pick.style.display='none'}
 else if(ss.length>1){pick.style.display='block';pick.innerHTML='이 쪽이 나온 구간을 고르세요:<br>';ss.forEach(s=>{const b=document.createElement('button');b.textContent=fmt(s.a)+' ~ '+fmt(s.b);b.onclick=()=>seek(s.a);pick.append(b)})}
 else{pick.style.display='block';pick.textContent='이 쪽은 영상에 나오지 않았어요.'}}
document.getElementById('prev').onclick=()=>curPage>1&&showPage(curPage-1,true);
document.getElementById('next').onclick=()=>curPage<PAGES.length&&showPage(curPage+1,true);
img.onclick=()=>showPage(curPage,true);
// 검색: 색인(index.json)에서 찾기. 검색어 끝의 조사는 떼고, 띄어쓰기 무시
const JOSA=/(으로|에서|에게|까지|부터|이라|라고|은|는|이|가|을|를|의|에|와|과|도|로|만)$/;
const norm=s=>(s||'').toLowerCase().replace(/\s+/g,'');
const qEl=document.getElementById('q'),res=document.getElementById('results');
const segItem=s=>{const seg=DATA_SEGS[s];return seg};
const DATA_SEGS=segs.slice().sort((a,b)=>a.a-b.a);
const esc=s=>s.replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function snippet(text,w){const i=text.toLowerCase().indexOf(w);const a=Math.max(0,i-24),b=Math.min(text.length,(i<0?0:i)+w.length+40);
 let s=(a>0?'…':'')+text.slice(a,b)+(b<text.length?'…':'');s=esc(s);return i<0?s:s.replace(new RegExp(w.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'),'gi'),m=>'<mark>'+m+'</mark>')}
function runSearch(){const raw=qEl.value.trim();if(!raw){res.hidden=true;list.hidden=false;return}
 const words=raw.toLowerCase().split(/\s+/).map(w=>w.length>2?w.replace(JOSA,''):w).filter(Boolean);
 const hits=INDEX.filter(e=>words.every(w=>norm(e.text).includes(norm(w))||e.tok.split(' ').includes(w)));
 res.hidden=false;list.hidden=true;res.innerHTML='';
 if(!hits.length){res.innerHTML='<div class="ghead">결과 없음</div>';return}
 const groups=new Map();hits.sort((a,b)=>a.t-b.t).forEach(h=>{const k=DATA_SEGS[h.seg]?DATA_SEGS[h.seg].i:-1;if(!groups.has(k))groups.set(k,[]);groups.get(k).push(h)});
 const head=document.createElement('div');head.className='ghead';head.textContent=`${hits.length}건 · 슬라이드 ${hits.filter(h=>h.src==='슬라이드').length} / PDF ${hits.filter(h=>h.src==='PDF').length} / 음성 ${hits.filter(h=>h.src==='음성').length}`;res.append(head);
 for(const [k,hs] of groups){const g=document.createElement('div');g.className='ghead';g.textContent=k>=0?(items[k].parent?items[k].parent.title+' › ':'')+items[k].n.title:'기타';res.append(g);
  hs.forEach(h=>{const b=document.createElement('button');b.className='hit';b.type='button';
   b.innerHTML=`<span class="w"><span class="src">${h.src}</span>${fmt(h.t)}${h.page?' · '+h.page+'쪽':''}</span><span class="x">${snippet(h.text,words[0])}</span>`;
   b.onclick=()=>{seek(h.t);const it=k>=0?items[k]:null;if(it&&it.n.pdf_page)showPage(it.n.pdf_page,false)};res.append(b)})}}
qEl.addEventListener('input',runSearch);
showPage(1,false);
</script></body></html>"""


def main(out, pdf, video_url=None):
    data = json.load(open(os.path.join(out, "tree.json"), encoding="utf-8"))
    pages = []
    for p in pymupdf.open(pdf):
        pix = p.get_pixmap(matrix=pymupdf.Matrix(1000 / p.rect.width, 1000 / p.rect.width))
        pages.append("data:image/jpeg;base64," + base64.b64encode(pix.tobytes("jpeg", jpg_quality=80)).decode())
    def load(name, default):
        p = os.path.join(out, name)
        return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else default
    index = [{k: e[k] for k in ("t", "seg", "src", "text", "tok", "page") if k in e}
             for e in load("index.json", [])]
    subs = [{"start": s["start"], "end": s["end"], "text": s["text"]} for s in load("subtitles.json", [])]
    html = (TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False))
            .replace("__PAGES__", json.dumps(pages))
            .replace("__INDEX__", json.dumps(index, ensure_ascii=False))
            .replace("__SUBS__", json.dumps(subs, ensure_ascii=False))
            .replace("__VIDEO_URL__", json.dumps(video_url)))
    path = os.path.join(out, "viewer.html")
    open(path, "w", encoding="utf-8").write(html)
    print("→", path, f"{len(html)//1024}KB")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
