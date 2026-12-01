"""일꾼: 서버와 따로 실행되며, 대기 중인 분석 작업을 하나씩 꺼내 처리한다.
CPU 우선순위를 낮추고 쓰는 CPU 수를 제한해서 분석 중에도 컴퓨터를 쓸 수 있게 한다."""
import os
import sys
import time
import traceback

CPU = max(1, (os.cpu_count() or 2) // 2)
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(k, str(CPU))

import cv2  # noqa: E402

import jobs  # noqa: E402
import run  # noqa: E402


def process(job):
    d = jobs.job_dir(job["id"])
    out = os.path.join(d, "out")
    last = [0.0]

    def progress(stage, pct):
        if pct >= 100 or time.time() - last[0] > 1:      # DB에 너무 자주 쓰지 않게
            jobs.update(job["id"], stage=stage, progress=int(pct))
            last[0] = time.time()

    run.main(os.path.join(d, job["video"]),
             os.path.join(d, job["pdf"]) if job["pdf"] else None,
             out=out,
             stt=os.path.join(d, job["stt"]) if job["stt"] else None,
             progress=progress,
             video_url=f"/jobs/{job['id']}/video",
             title=job["title"])


def main():
    try:
        os.nice(10)                       # 우선순위 낮추기 (Windows에서는 무시)
    except (AttributeError, OSError):
        pass
    cv2.setNumThreads(CPU)
    jobs.requeue_stuck()
    print(f"[일꾼] 시작 (CPU {CPU}개 사용)", flush=True)
    while True:
        job = jobs.claim_next()
        if not job:
            time.sleep(2)
            continue
        print(f"[일꾼] 작업 {job['id']} 시작: {job['title']}", flush=True)
        try:
            process(job)
            jobs.update(job["id"], status="done", stage="완료", progress=100, finished=time.time())
            print(f"[일꾼] 작업 {job['id']} 완료", flush=True)
        except Exception as e:
            traceback.print_exc()
            jobs.update(job["id"], status="failed", stage="실패", error=f"{type(e).__name__}: {e}",
                        finished=time.time())


if __name__ == "__main__":
    sys.exit(main())
