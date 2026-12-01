"""외부 프로그램(Tesseract, FFmpeg) 위치 찾기.
PATH에 없어도 Windows 기본 설치 위치·winget 설치 위치에서 찾는다 (설치 직후 창을 새로 열지 않아도 동작)."""
import glob
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
TESSDATA = os.path.join(HERE, "tessdata")          # install_extras.py가 한국어 데이터를 받는 곳


def _first(paths):
    for p in paths:
        for q in glob.glob(os.path.expandvars(p)):
            if os.path.isfile(q):
                return q
    return None


def find_tesseract():
    return shutil.which("tesseract") or _first([
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe",
    ])


def tessdata_dir():
    """프로그램 폴더의 tessdata(kor+eng)가 있으면 그걸 쓴다."""
    ok = all(os.path.isfile(os.path.join(TESSDATA, f"{l}.traineddata")) for l in ("kor", "eng"))
    return TESSDATA if ok else None


def _find_ff(name):
    exe = name + (".exe" if os.name == "nt" else "")
    return shutil.which(name) or _first([
        rf"%LOCALAPPDATA%\Microsoft\WinGet\Links\{exe}",
        rf"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\*\bin\{exe}",
        rf"C:\ffmpeg\bin\{exe}",
    ])


def ffmpeg():
    return _find_ff("ffmpeg") or "ffmpeg"


def ffprobe():
    return _find_ff("ffprobe") or "ffprobe"
