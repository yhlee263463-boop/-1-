"""SlideCut STT: 강의 영상 전체를 한 번에 자막(JSON)으로 바꿉니다.
모델은 프로그램 폴더의 models/ 안에 있는 것만 씁니다 (인터넷 필요 없음).

준비:  pip install faster-whisper
       python download_model.py          ← 처음 한 번만 (models/ 폴더 생성)
실행:  python stt.py 강의.mp4
       python stt.py 강의.mp4 --model medium --terms "Greedy, Knapsack"
결과:  강의.stt.json

다른 모듈(작업 관리의 일꾼)에서는 transcribe()를 바로 불러 쓰면 됩니다.
"""
import argparse
import json
import os
import time

os.environ["HF_HUB_OFFLINE"] = "1"  # 실수로라도 인터넷에서 받지 않게 막기

from faster_whisper import WhisperModel  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(HERE, "models")


def model_path(name):
    path = os.path.join(MODELS_DIR, f"faster-whisper-{name}")
    if not os.path.isfile(os.path.join(path, "model.bin")):
        raise FileNotFoundError(
            f"모델이 없어요: {path}\n먼저 'python download_model.py {name}'을 실행하세요.")
    return path


def transcribe(video, model="small", terms="", threads=None, on_progress=None):
    """영상 → [{"start","end","text"}, ...]. on_progress(0~100)로 진행률을 알려줌."""
    threads = threads or max(1, (os.cpu_count() or 2) // 2)  # CPU 절반만 사용
    m = WhisperModel(model_path(model), device="cpu", compute_type="int8",
                     cpu_threads=threads)
    prompt = f"이 강의에는 다음 용어가 나옵니다: {terms}" if terms else None
    segments, info = m.transcribe(video, language="ko", initial_prompt=prompt,
                                  vad_filter=True)  # 말 없는 구간 건너뛰기
    result = []
    for s in segments:  # 영상 전체를 한 번에 처리 (구간별로 자르지 않음)
        result.append({"start": round(s.start, 2), "end": round(s.end, 2),
                       "text": s.text.strip()})
        if on_progress and info.duration:
            on_progress(min(100.0, s.end / info.duration * 100))
    return {"video": os.path.basename(video), "model": model,
            "duration": round(info.duration, 2), "segments": result}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("video", help="영상 파일 경로 (mp4 등)")
    p.add_argument("--model", default="small", help="tiny / base / small / medium")
    p.add_argument("--terms", default="", help="교안의 전문용어를 쉼표로 (받아 적기 힌트)")
    p.add_argument("--threads", type=int, default=None, help="쓸 CPU 수 (기본: 절반)")
    a = p.parse_args()

    t0 = time.time()
    data = transcribe(a.video, a.model, a.terms, a.threads,
                      on_progress=lambda pct: print(f"\r진행 {pct:5.1f}%", end="", flush=True))
    out = os.path.splitext(a.video)[0] + ".stt.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"\n완료: 문장 {len(data['segments'])}개, {(time.time()-t0)/60:.1f}분 걸림 → {out}")


if __name__ == "__main__":
    main()
