"""Number-plate text clean-up, Pakistan format rules and multi-frame voting."""
from __future__ import annotations

import re
from collections import Counter, defaultdict

# Words printed on Pakistani plates that are not part of the registration
_NOISE_WORDS = ("ISLAMABAD", "BALOCHISTAN", "PAKISTAN", "PUNJAB", "SINDH", "GOVT", "KPK", "ICT", "GB", "AJK")

_TO_LETTER = {"0": "O", "1": "I", "2": "Z", "4": "A", "5": "S", "6": "G", "7": "T", "8": "B"}
_TO_DIGIT = {"O": "0", "Q": "0", "D": "0", "U": "0", "I": "1", "L": "1", "J": "1", "T": "7",
             "Z": "2", "S": "5", "B": "8", "G": "6", "A": "4"}


def clean(raw: str) -> str:
    s = re.sub(r"[^A-Z0-9]", "", (raw or "").upper())
    for w in _NOISE_WORDS:
        # only strip long noise words (short ones could be a real prefix)
        if len(w) >= 5:
            s = s.replace(w, "")
    return s


def _letter_like(c: str) -> bool:
    return c.isalpha() or c in _TO_LETTER


def _digit_like(c: str) -> bool:
    return c.isdigit() or c in _TO_DIGIT


def pakistan_format(raw: str) -> tuple[str, bool]:
    """Return (formatted_plate, is_valid_pk_format).

    Common Pakistani registrations: 2–3 letters followed by 1–4 digits
    (e.g. LEA-1234, ABC-123), sometimes with a 2-digit registration year
    (e.g. LEB-07-1234).
    """
    s = clean(raw)
    if len(s) < 3:
        return s, False
    best = None
    for k in (3, 2, 4, 1):  # number of leading letters, most likely first
        if k >= len(s):
            continue
        pre, suf = s[:k], s[k:]
        if not (1 <= len(suf) <= 6):
            continue
        if not all(_letter_like(c) for c in pre) or not all(_digit_like(c) for c in suf):
            continue
        # prefer splits that need fewer corrections
        fixes = sum(1 for c in pre if not c.isalpha()) + sum(1 for c in suf if not c.isdigit())
        # 2–3 letter prefixes are by far the most common in Pakistan
        score = fixes * 2 + (0 if k in (2, 3) else 3) + (0 if len(suf) <= 4 else 1)
        if best is None or score < best[0]:
            best = (score, pre, suf)
    if best is None:
        return s, False
    _, pre, suf = best
    pre = "".join(c if c.isalpha() else _TO_LETTER[c] for c in pre)
    suf = "".join(c if c.isdigit() else _TO_DIGIT[c] for c in suf)
    if len(suf) >= 5:  # 2-digit year + 3/4 digit number
        return f"{pre}-{suf[:2]}-{suf[2:]}", 2 <= len(pre) <= 3
    return f"{pre}-{suf}", 2 <= len(pre) <= 3 and 1 <= len(suf) <= 4


def normalise(raw: str, region: str = "PK") -> tuple[str | None, bool]:
    """Return (plate, is_region_valid). None when the text is not usable."""
    s = clean(raw)
    if len(s) < 3 or len(s) > 11:
        return None, False
    if region.upper() == "PK":
        plate, ok = pakistan_format(s)
        if ok:
            return plate, True
        # still accept a plausible generic plate (foreign or unusual plates)
        if 4 <= len(s) <= 10 and any(c.isdigit() for c in s) and any(c.isalpha() for c in s):
            return s, False
        return None, False
    if 4 <= len(s) <= 10 and any(c.isdigit() for c in s):
        return s, True
    return None, False


def vote(reads: list[tuple[str, float]]) -> tuple[str | None, float]:
    """Combine several (plate, confidence) reads into one result.

    Character-level voting among reads of the most common length, weighted by
    confidence. Returns (plate, agreement 0..1).
    """
    reads = [(p, max(0.01, float(c))) for p, c in reads if p]
    if not reads:
        return None, 0.0
    if len(reads) == 1:
        return reads[0][0], min(1.0, reads[0][1]) * 0.6
    by_len: dict[int, float] = defaultdict(float)
    for p, c in reads:
        by_len[len(p)] += c
    L = max(by_len, key=by_len.get)
    same = [(p, c) for p, c in reads if len(p) == L]
    total = sum(c for _, c in same)
    chars = []
    agreement = []
    for i in range(L):
        votes: Counter = Counter()
        for p, c in same:
            votes[p[i]] += c
        ch, w = votes.most_common(1)[0]
        chars.append(ch)
        agreement.append(w / total)
    plate = "".join(chars)
    conf = (sum(agreement) / L) * min(1.0, total / len(same)) * min(1.0, 0.5 + 0.1 * len(same))
    return plate, float(round(min(1.0, conf), 3))


def similar(a: str | None, b: str | None, max_dist: int = 1) -> bool:
    if not a or not b:
        return False
    a, b = a.replace("-", ""), b.replace("-", "")
    if abs(len(a) - len(b)) > max_dist:
        return False
    # Levenshtein distance (small strings)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] <= max_dist
