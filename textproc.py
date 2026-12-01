"""한국어 글자 처리: Kiwi 형태소 분석 (조사를 떼어 '그리디는/그리디를' → '그리디')."""
from functools import lru_cache

from kiwipiepy import Kiwi

_kiwi = Kiwi()
KEEP = ("NN", "SL", "SH", "XR", "VV", "VA")   # 명사, 영어, 한자, 어근, 동사, 형용사


@lru_cache(maxsize=4096)
def tokens(text):
    return tuple(t.form.lower() for t in _kiwi.tokenize(text or "") if t.tag.startswith(KEEP))


def nouns(text):
    return {t.form.lower() for t in _kiwi.tokenize(text or "")
            if t.tag.startswith(("NN", "SL")) and len(t.form) > 1}
