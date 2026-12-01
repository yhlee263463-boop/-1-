"""추가 준비물 자동 설치 (setup_windows.bat이 부름)
1) Tesseract 한국어·영어 글자 데이터를 프로그램 폴더 tessdata/ 에 받기 (관리자 권한 불필요)
2) (선택) 음성 인식 모델을 models/ 에 받기:  python install_extras.py --stt-model small
"""
import os
import subprocess
import sys
import urllib.request

from tools import TESSDATA, find_tesseract

URL = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/{}.traineddata"


def tesseract_has_korean():
    t = find_tesseract()
    if not t:
        return False
    out = subprocess.run([t, "--list-langs"], capture_output=True, text=True)
    return "kor" in (out.stdout + out.stderr).split()


def get_tessdata():
    os.makedirs(TESSDATA, exist_ok=True)
    for lang in ("eng", "kor", "osd"):
        path = os.path.join(TESSDATA, f"{lang}.traineddata")
        if os.path.isfile(path) and os.path.getsize(path) > 100_000:
            continue
        print(f"  {lang}.traineddata 받는 중...", flush=True)
        urllib.request.urlretrieve(URL.format(lang), path + ".part")
        os.replace(path + ".part", path)
    print("  글자 데이터 준비 완료:", TESSDATA)


def main():
    if "--stt-model" in sys.argv:
        size = sys.argv[sys.argv.index("--stt-model") + 1]
        subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "download_model.py"), size],
                       check=True)
        return
    print("[글자 데이터] Tesseract 한국어·영어 데이터 확인")
    get_tessdata()


if __name__ == "__main__":
    main()
