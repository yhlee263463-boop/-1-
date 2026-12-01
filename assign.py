"""자막 배정: 자막 문장을 알맞은 구간에 나눠 넣는다.

감소정복 ③  구간 시작점은 시간순으로 정렬돼 있으므로, 문장 시작 시각이 들어갈 구간을
            가운데와 비교하며 반씩 좁혀 찾는다 (이진 탐색).
"""
from textproc import nouns

BOUNDARY = 3.0   # 슬라이드를 넘기기 직전 이 시간 안에 시작한 문장은 다음 슬라이드 얘기일 수 있음


def find_segment(starts, t):
    """starts[k] <= t 인 가장 큰 k (없으면 0)."""
    lo, hi, ans = 0, len(starts) - 1, 0
    while lo <= hi:
        mid = (lo + hi) // 2
        if starts[mid] <= t:
            ans, lo = mid, mid + 1      # 더 늦은 구간일 수 있음 → 앞쪽 절반 버림
        else:
            hi = mid - 1                # 더 이른 구간 → 뒤쪽 절반 버림
    return ans


def _overlap(a, b):
    return len(a & b) / (len(a) or 1)


def assign(subs, starts, slide_texts):
    """subs: [{"start","end","text"}], starts: 구간 시작 목록, slide_texts: 구간별 슬라이드 글자.
    돌려줌: 문장마다 seg(0부터) 를 붙인 목록."""
    slide_nouns = [nouns(t) for t in slide_texts]
    out = []
    for s in subs:
        k = find_segment(starts, s["start"])
        moved = False
        nxt = k + 1
        if nxt < len(starts) and starts[nxt] - s["start"] <= BOUNDARY:
            w = nouns(s["text"])
            if _overlap(w, slide_nouns[nxt]) > _overlap(w, slide_nouns[k]):
                k, moved = nxt, True    # 다음 슬라이드 내용과 더 비슷하면 옮김
        out.append({**s, "seg": k, "moved": moved})
    return out
