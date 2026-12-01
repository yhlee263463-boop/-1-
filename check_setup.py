"""설치 확인: 프로그램 실행에 필요한 것이 다 있는지 검사하고, 없으면 해결 방법을 알려준다."""
import importlib
import shutil
import subprocess
import sys

ok = True


def report(good, name, fix=""):
    global ok
    print(("  [OK]   " if good else "  [문제] ") + name)
    if not good:
        ok = False
        print("         → " + fix)


print("SlideCut 설치 확인")
report(sys.version_info >= (3, 10), f"Python {sys.version.split()[0]}", "Python 3.10 이상을 설치하세요.")

for mod, pkg in [("cv2", "opencv-python"), ("numpy", "numpy"), ("pymupdf", "pymupdf"),
                 ("rapidfuzz", "rapidfuzz"), ("pytesseract", "pytesseract"), ("kiwipiepy", "kiwipiepy"),
                 ("fastapi", "fastapi"), ("uvicorn", "uvicorn"), ("multipart", "python-multipart")]:
    try:
        importlib.import_module(mod)
        report(True, f"패키지 {pkg}")
    except Exception:
        report(False, f"패키지 {pkg}", "setup_windows.bat 을 다시 실행하세요.")

import os
from tools import find_tesseract, tessdata_dir, ffmpeg
tess = find_tesseract()
report(bool(tess), "Tesseract (글자 읽기)",
       "setup_windows.bat 을 다시 실행하거나,  winget install -e --id UB-Mannheim.TesseractOCR  을 실행하세요.")
if tess:
    env = dict(os.environ)
    if tessdata_dir():
        env["TESSDATA_PREFIX"] = tessdata_dir()
    out = subprocess.run([tess, "--list-langs"], capture_output=True, text=True, env=env)
    langs = (out.stdout + out.stderr).split()
    report("kor" in langs and "eng" in langs, "Tesseract 한국어(kor)·영어(eng) 데이터",
           "python install_extras.py  를 실행하세요 (인터넷 필요).")

ff = ffmpeg()
report(bool(shutil.which(ff) or os.path.isfile(ff)), "FFmpeg",
       "winget install -e --id Gyan.FFmpeg  을 실행하세요.")

model_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")
has_model = os.path.isdir(model_dir) and any(os.path.isfile(os.path.join(model_dir, d, "model.bin"))
                                              for d in os.listdir(model_dir))
print(("  [OK]   " if has_model else "  [선택] ") + "음성 인식 모델 (models/)" +
      ("" if has_model else " - 음성 인식을 쓰려면:  python install_extras.py --stt-model small"))

print()
print("모두 준비됐어요. run_windows.bat 을 실행하세요." if ok else "[문제] 항목을 해결한 뒤 이 확인을 다시 해 보세요:  python check_setup.py")
