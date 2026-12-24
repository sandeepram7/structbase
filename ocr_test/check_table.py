"""Ground truth check for Appendix 19.1/2 (PDF part 1, page 1239).
Each pair = (metric value, customary value) printed on the SAME row in the book.
Score 1: is the number present at all?  Score 2: is it on the same row as its partner?"""
import re, sys

ROWS = [("2.204 62", "0.907 185"), ("35.2740", "907.185"), ("1.102 31", "0.453 592"),
        ("2204.62", "28.3495"), ("0.035 274", "1.555 17"), ("0.671 969", "1.488 16"),
        ("3.547 99", "0.281 849"), ("0.204 816", "4.882 43"), ("0.029 494", "33.9057"),
        ("3.277 06", "305.152"), ("0.062 428", "16.0185"), ("1.685 56", "0.593 276"),
        ("0.842 778", "1.186 55"), ("23.7304", "0.042 140 1"), ("0.984 207", "1.016 05"),
        ("112.404", "8.896 44"), ("0.112 404", "4.448 22"), ("8.850 75", "0.112 985"),
        ("0.368 781", "2.711 64"), ("0.068 521 8", "14.5939"), ("0.034 260 9", "175.127"),
        ("0.072 518 8", "13.7895"), ("10.4427", "95.7605"), ("145.038", "6.894 76"),
        ("20.8854", "6.894 76"), ("0.277 778", "3.6"), ("0.947 817", "1.055 06"),
        ("1.341 02", "0.745 700"), ("3.412 14", "745.700"), ("0.737 562", "0.293 071")]

def norm(s):  # "2.204 62" and "2.20462" count as the same number
    return re.sub(r"(?<=\d)[ \u2009\u00a0](?=\d)", "", s)

for name in sys.argv[1:]:
    lines = [norm(l) for l in open(name, encoding="utf-8").read().splitlines()]
    text = "\n".join(lines)
    found = same_row = 0
    missing = []
    for a, b in ROWS:
        a, b = norm(a), norm(b)
        found += (a in text) + (b in text)
        if a not in text: missing.append(a)
        if b not in text: missing.append(b)
        same_row += any(a in l and b in l for l in lines)
    print(f"{name}: numbers found {found}/{2*len(ROWS)}, pairs on same row {same_row}/{len(ROWS)}")
    print("   missing:", missing)
