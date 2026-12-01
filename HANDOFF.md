# SlideCut 인계 문서 — 음성 인식(STT) 담당자용

강의 영상과 교안 PDF를 올리면 목차를 자동으로 만들고, 목차·교안·검색으로 영상 위치를 찾아가는 프로그램이에요.
화면 처리, PDF 처리, 업로드, 작업 관리, 시청 화면까지는 만들어 두었고, **음성 인식 부분을 이어서 완성**해 주시면 돼요.
설계 전체는 `docs/SlideCut_design.html`을 브라우저로 열어 보세요.

---

## 1. 처음 실행하기 (Windows)

1. 이 폴더를 원하는 곳에 둬요. 경로에 한글이나 공백이 없으면 더 안전해요. 예: `C:\dev\slidecut`
2. **`setup_windows.bat` 더블클릭**. 아래를 자동으로 처리해요.
   - 없으면 설치: Python 3.12, Tesseract(글자 읽기), FFmpeg (winget 사용)
   - 가상환경(`venv/`) 생성, 파이썬 패키지 설치
   - 한국어·영어 글자 데이터를 `tessdata/`에 받기
   - (Y를 고르면) 음성 인식 모델 `models/faster-whisper-small/` 받기 (약 0.5GB)
   - 마지막에 설치 확인 결과 표시 (`check_setup.py`)
3. **`run_windows.bat` 더블클릭**. 브라우저에 http://localhost:8000 이 열려요.
4. `samples/demo_lecture.pdf`와 시연용 강의 영상을 올려서 동작을 확인해요. 영상은 용량이 커서 따로 전달받으세요.

자동 설치가 안 될 때:
- winget이 없는 경우: Microsoft Store에서 '앱 설치 관리자'를 업데이트하세요.
- 직접 설치하는 경우:
  - Python: python.org (설치 때 "Add python.exe to PATH" 체크)
  - Tesseract: `github.com/UB-Mannheim/tesseract/wiki`의 w64 설치 파일 (Korean 체크)
  - FFmpeg: `winget install Gyan.FFmpeg`
- 확인: `venv\Scripts\activate` 후 `python check_setup.py`

---

## 2. 폴더 구조

| 파일 | 하는 일 (설계 문서의 모듈) |
|---|---|
| `app.py` | 일꾼 + 서버를 한 번에 실행 |
| `server.py` | 입력 처리, 화면↔서버 통로 (FastAPI): 업로드 검사, 작업 목록, 영상 전송 |
| `jobs.py` / `worker.py` | 작업 관리 (SQLite) / 일꾼 (뒤에서 하나씩 분석, 진행률 기록) |
| `run.py` | **분석 전체 흐름**. 명령어로도 실행 가능 |
| `frame.py`, `compare.py` | 프레임 추출, 장면 비교 |
| `segment.py` | 구간 처리 (감소정복 ①전환 검출, ②기준값 보정) |
| `ocr.py`, `structure.py`, `match.py` | OCR, 구조 처리, 페이지 매칭(+교안 위치 정렬) |
| `tree.py` | 트리 (최종 목차 데이터) |
| **`stt.py`** | **STT — 지금은 따로 실행하는 스크립트** (`transcribe()` 함수 있음) |
| **`download_model.py`** | **음성 인식 모델을 `models/`에 받기** |
| **`assign.py`** | **자막 배정 (감소정복 ③ 이진 탐색) — 완성, 테스트 문장으로만 확인** |
| `textproc.py`, `index.py` | 한국어 형태소 분석(Kiwi), 색인(SQLite FTS5) — 음성 항목 포함 |
| `viewer.py` | 시청 화면 (목차·교안·검색·**자막 표시**, 감소정복 ⑤) |
| `tools.py`, `check_setup.py`, `install_extras.py` | 외부 프로그램 찾기, 설치 확인, 추가 데이터 받기 |
| `samples/` | 시연용 교안 PDF, 시연용 결과(`demo_result/viewer.html`), 자막 파일 형식 예시 |
| `tests/make_variants.sh` | 변형 강의 영상 만들기 (얼굴 화면, 되돌아가기, 긴 강의) |

---

## 3. 음성 인식: 지금 상태

```
[지금]  stt.py 를 따로 실행 → 강의.stt.json → 업로드 화면 '자막 JSON' 칸에 함께 올림
                                             ↓
        run.py:  assign.py(자막 배정) → index.py(음성 검색) → viewer(자막 표시)
```

- `stt.py`: faster-whisper, 영상 전체를 한 번에 처리, `vad_filter`, 한국어, `initial_prompt`로 용어 힌트, CPU 절반만 사용.
- 모델은 `models/`에서만 읽고 인터넷 접속은 막아 둠 (`HF_HUB_OFFLINE=1`).
- 자막 파일 형식은 `samples/stt_format_example.json`과 같아요.
  `{"segments": [{"start": 초, "end": 초, "text": "문장"}, ...]}`
- **실제 강의 음성으로는 아직 한 번도 돌려보지 않았어요.** 개발 환경에서 모델을 받을 수 없었어요.
  자막 배정·검색·자막 표시는 형식 예시 같은 테스트 문장으로만 확인했어요.

## 4. 해 주실 일 (우선순위 순)

1. **실제 강의로 `stt.py` 돌려보기**
   `python stt.py 강의.mp4 --terms "main, fct, 스택, 지역변수"`
   → 업로드 화면에서 영상 + 교안 + 자막 JSON을 함께 올려 자막·음성 검색을 확인해요.
   → 정확도(특히 영어 용어)와 걸린 시간을 기록해요. small과 medium도 비교해요.
2. **일꾼 안에서 자동으로 STT 실행** — `run.py`의 `TODO(음성 인식 담당)` 위치
   - 자막 JSON이 없고 모델이 있으면 `stt.transcribe()`를 바로 부르기
   - 진행률 연결: 지금은 40~90%가 OCR이에요. STT가 가장 오래 걸리니 구간을 다시 나눠 주세요.
   - 결과를 `out/`에 저장해서 다시 분석할 때 재사용
   - 모델이 없을 때의 안내: 진행 화면에 "음성 인식 모델이 없어 자막 없이 완료"처럼 표시
3. **용어 힌트 자동화**: 구간 OCR 글자·교안 글자에서 영어·전문용어를 뽑아 `terms`로 넘기기
   - 팀 결정 필요: OCR이 끝난 뒤 힌트를 주고 돌릴지(정확), 동시에 돌리고 나중에 고칠지(빠름)
4. **영어 슬라이드 ↔ 한국어 발음 맞추기** ("Greedy" ↔ "그리디"): 자막 배정·검색 전에 같은 단어로 맞추기
5. (다음 단계) **소구간 마크** — 설계 문서의 감소정복 ④. 자막이 있어야 만들 수 있어요.

## 5. 알아 둘 점

- `assign.py`: 구간 경계 3초 안에 시작한 문장은 다음 슬라이드 내용과 더 비슷하면 다음 구간으로 옮겨요 (`BOUNDARY`).
- 시청 화면 자막은 `out/subtitles.json`에서 읽어 `viewer.html`에 넣어요. `start`/`end`/`text`만 쓰면 돼요.
- 강의 영상은 교수님·학교 저작물이에요. 지금은 시청 화면 재생 때문에 `data/jobs/`에 보관해요. 지울지는 팀이 정해야 해요.
- 시연용 영상은 HEVC라 Chrome에서 재생이 안 될 수 있어요. Edge를 쓰거나 H.264로 바꿔서 쓰세요.
- 확인용 명령: `python run.py 영상.mp4 교안.pdf --out 결과폴더 [--stt 자막.json]` → `결과폴더/viewer.html`
