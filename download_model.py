"""SlideCut: 음성 인식 모델을 프로그램 폴더(models/) 안에 한 번만 내려받습니다.
이후 stt.py는 인터넷 없이 이 폴더의 모델만 씁니다.

설치:  pip install faster-whisper
실행:  python download_model.py            (기본: small)
       python download_model.py medium     (더 정확, 약 1.5GB)
"""
import os
import sys

from huggingface_hub import snapshot_download  # faster-whisper 설치 시 같이 설치됨

SIZES = {"tiny", "base", "small", "medium"}

name = sys.argv[1] if len(sys.argv) > 1 else "small"
if name not in SIZES:
    sys.exit(f"모델 이름은 {sorted(SIZES)} 중 하나여야 해요.")

here = os.path.dirname(os.path.abspath(__file__))
target = os.path.join(here, "models", f"faster-whisper-{name}")
print(f"내려받는 중: Systran/faster-whisper-{name} → {target}")
snapshot_download(repo_id=f"Systran/faster-whisper-{name}", local_dir=target)
print("완료. 이제 인터넷 없이 stt.py를 실행할 수 있어요.")
