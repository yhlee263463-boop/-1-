"""SlideCut 실행 (한 번에): 일꾼을 따로 띄우고 서버를 켠다.
  python app.py            → 브라우저에서 http://localhost:8000
"""
import os
import subprocess
import sys

import uvicorn

HERE = os.path.dirname(os.path.abspath(__file__))

if __name__ == "__main__":
    worker = subprocess.Popen([sys.executable, os.path.join(HERE, "worker.py")], cwd=HERE)
    try:
        uvicorn.run("server:app", host="127.0.0.1", port=int(os.environ.get("PORT", 8000)), app_dir=HERE)
    finally:
        worker.terminate()
