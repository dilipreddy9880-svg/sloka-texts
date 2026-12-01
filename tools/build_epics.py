#!/usr/bin/env python3
"""
Builds Sloka's Ramayana and Mahabharata data from free sources (2026-12-02). Reads only data/epics/raw/ (parsed as
data, never executed) and writes the publishable repository tree to data/epics/sloka-texts/.

Sources (see that folder's README for licences):
  - Valmiki Ramayana Sanskrit, numbered kanda.sarga.shloka: DharmicData (ODbL), ValmikiRamayana/*.json.
    Its "translation" and "word_meanings" fields are NOT used: they come from a modern translation (IIT Kanpur /
    Rashtriya Sanskrit Vidyapeetham) that no open licence covers.
  - English for both epics, verse by verse: M. N. Dutt's translations (1890s, public domain), as extracted in the
    Itihasa corpus (Sanskrit + English pairs, in reading order, no verse numbers).
  - Mahabharata story: K. M. Ganguli's complete prose translation (1883-1896, public domain), Project Gutenberg 15474-7.

Ramayana: each Itihasa pair is matched to its numbered shloka by shared Sanskrit letter groups, then kept only when it
agrees with the reading order. Mahabharata: Ganguli gives the sections; Itihasa pairs are placed in a section when
their English shares enough rare words with Ganguli's English for that section, smoothed so neighbours agree.

Usage: python3 scripts/epics/build_epics.py   (prints a quality report; writes quality/report.json)
"""
import json, math, re, unicodedata, collections, pathlib, hashlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
RAW = ROOT / "data/epics/raw"
OUT = ROOT / "data/epics/sloka-texts"

KANDAS = [
    ("1_balakanda", "Bala Kanda", "बालकाण्ड"),
    ("2_ayodhyakanda", "Ayodhya Kanda", "अयोध्याकाण्ड"),
    ("3_aranyakanda", "Aranya Kanda", "अरण्यकाण्ड"),
    ("4_kishkindhakanda", "Kishkindha Kanda", "किष्किन्धाकाण्ड"),
    ("5_sundarakanda", "Sundara Kanda", "सुन्दरकाण्ड"),
    ("6_yudhhakanda", "Yuddha Kanda", "युद्धकाण्ड"),
    ("7_uttarakanda", "Uttara Kanda", "उत्तरकाण्ड"),
]
PARVAS_SA = ["आदिपर्व", "सभापर्व", "वनपर्व", "विराटपर्व", "उद्योगपर्व", "भीष्मपर्व", "द्रोणपर्व", "कर्णपर्व", "शल्यपर्व",
             "सौप्तिकपर्व", "स्त्रीपर्व", "शान्तिपर्व", "अनुशासनपर्व", "आश्वमेधिकपर्व", "आश्रमवासिकपर्व", "मौसलपर्व",
             "महाप्रास्थानिकपर्व", "स्वर्गारोहणपर्व"]
PARVAS_EN = ["Adi Parva", "Sabha Parva", "Vana Parva", "Virata Parva", "Udyoga Parva", "Bhishma Parva", "Drona Parva",
             "Karna Parva", "Shalya Parva", "Sauptika Parva", "Stri Parva", "Shanti Parva", "Anushasana Parva",
             "Ashvamedhika Parva", "Ashramavasika Parva", "Mausala Parva", "Mahaprasthanika Parva", "Svargarohana Parva"]

# ── Cleaning ──────────────────────────────────────────────────────────────────────────────────────────────────────
OCR = str.maketrans({"ş": "ṣ", "ș": "ṣ", "Ş": "Ṣ", "Ș": "Ṣ", "ņ": "ṇ", "Ņ": "Ṇ", "ä": "ā", "ă": "ā", "å": "ā",
                     "á": "ā", "ã": "ā", "ț": "ṭ", "Ț": "Ṭ", "ı": "i", "О": "O", "о": "o", "ć": "ś", "Ć": "Ś",
                     "ſ": "ś", "ü": "ū", "š": "ś"})
DEVA = re.compile(r"[ऀ-ॿ]")


def clean_en(s: str):
    """Dutt's English as scanned: fix letters the scanner misread, drop footnotes. None when the line is unusable."""
    s = s.strip().translate(OCR)
    s = re.sub(r"\s*\*.*$", "", s)  # footnotes start with an asterisk and run to the end of the line
    s = re.sub(r"\s+", " ", s).strip()
    if not s or DEVA.search(s) or len(s) < 12:
        return None
    return s


def norm_sa(s: str):
    """Sanskrit reduced to the letters that survive spelling differences between editions (for matching only)."""
    s = re.sub(r"॥.*?॥", "", s)
    s = re.sub(r"[ङञणनम]्(?=[क-ह])", "ं", s)
    s = re.sub(r"[^अ-हा-ौॠ-ॣ]", "", s)  # vowels, consonants, vowel signs only
    return s


def grams(s: str, n=4):
    return {s[i : i + n] for i in range(max(0, len(s) - n + 1))}


def fold(s: str):
    """English names with diacritics → Ganguli's spelling (ś/ṣ → sh, ā → a …), lower case."""
    s = s.lower().replace("ś", "sh").replace("ṣ", "sh").replace("ṛ", "ri").replace("ṝ", "ri")
    s = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def lis(idx_vals):
    """Indices of a longest strictly increasing subsequence of (i, value) pairs (patience sorting)."""
    import bisect
    tails, tails_i, prev = [], [], {}
    for i, v in idx_vals:
        k = bisect.bisect_left(tails, v)
        if k == len(tails):
            tails.append(v); tails_i.append(i)
        else:
            tails[k] = v; tails_i[k] = i
        prev[i] = tails_i[k - 1] if k else None
    out, cur = [], tails_i[-1] if tails_i else None
    while cur is not None:
        out.append(cur); cur = prev[cur]
    return set(out)


# ── Itihasa ───────────────────────────────────────────────────────────────────────────────────────────────────────
def load_itihasa():
    files = []
    for f in ("train", "dev", "test"):
        sn = (RAW / f"itihasa/{f}.sn").read_text().split("\n")
        en = (RAW / f"itihasa/{f}.en").read_text().split("\n")
        assert len(sn) == len(en), f
        files.append((f, sn, en))
    return files


# ── Ramayana ──────────────────────────────────────────────────────────────────────────────────────────────────────
def build_ramayana(itihasa, report):
    shlokas = []  # (kanda, sarga, n, text)
    for k, (f, _, _) in enumerate(KANDAS, 1):
        for x in json.loads((RAW / f"dharmicdata/{f}.json").read_text()):
            shlokas.append((k, x["sarg"], x["shloka"], x["text"].strip()))
    norm = [norm_sa(s[3]) for s in shlokas]
    df = collections.Counter(g for n in norm for g in grams(n))
    index = collections.defaultdict(list)
    for i, n in enumerate(norm):
        for g in grams(n):
            if df[g] <= 40:
                index[g].append(i)

    english = collections.defaultdict(list)  # shloka index → Dutt English parts (in order)
    used_lines = {f: set() for f, _, _ in itihasa}
    scanned = matched = 0
    for f, sn, en in itihasa:
        hits = []  # (line, shloka index, score)
        for li, s in enumerate(sn):
            q = grams(norm_sa(s))
            if len(q) < 8:
                continue
            votes = collections.Counter()
            for g in q:
                for i in index.get(g, ()):
                    votes[i] += 1
            if not votes:
                continue
            (best, v1), *rest = votes.most_common(2) + [(None, 0)]
            v2 = rest[0][1] if rest else 0
            score = v1 / max(len(q), len(grams(norm[best])))
            # The GitHub text splits words apart (तत् श्रुत्वा) where Dutt's edition joins them (तच्छ्रुत्वा), so true
            # matches can share few letter groups; reading order below does the real filtering.
            if score >= 0.12 and v1 >= 1.3 * v2:
                hits.append((li, best, score))
        scanned += len(sn)
        # Keep matches that follow reading order (drops stray hits, e.g. Rama's story retold in the Mahabharata).
        keep = lis([(li, best) for li, best, _ in hits])
        kept = sorted((li, best) for li, best, _ in hits if li in keep)
        # The Ramayana is the opening block of each file: up to the last 200-line window where 15% or more lines match.
        rate = collections.Counter(li // 200 for li, _ in kept)
        end_w = 0
        while rate.get(end_w, 0) >= 15 or rate.get(end_w + 1, 0) >= 15:
            end_w += 1
        region_end = end_w * 200
        kept = [(li, b) for li, b in kept if li < region_end]
        # Fill short gaps where the line gap equals the verse gap inside one sarga (same verse division).
        filled = list(kept)
        for (la, a), (lb, b) in zip(kept, kept[1:]):
            if 1 < lb - la == b - a <= 6 and shlokas[a][:2] == shlokas[b][:2]:
                filled += [(la + t, a + t) for t in range(1, lb - la)]
        for li, best in sorted(filled):
            e = clean_en(en[li])
            if e:
                english[best].append(e)
                matched += 1
        used_lines[f].update(range(region_end))
        report.setdefault("ramayanaRegions", {})[f] = region_end

    kandas, counts = [], []
    for k, (f, title, title_sa) in enumerate(KANDAS, 1):
        sargas = collections.OrderedDict()
        for i, (kk, s, n, text) in enumerate(shlokas):
            if kk != k:
                continue
            en = " ".join(english.get(i, [])) or None
            sargas.setdefault(s, []).append([n, text, en])
        with_en = sum(1 for v in sargas.values() for x in v if x[2])
        total = sum(len(v) for v in sargas.values())
        kandas.append({"kanda": k, "title": title, "titleSa": title_sa, "sargas": [{"n": s, "verses": v} for s, v in sargas.items()]})
        counts.append({"kanda": k, "title": title, "sargas": len(sargas), "verses": total, "withEnglish": with_en})
    report["ramayana"] = {"itihasaLinesMatched": matched, "kandas": counts,
                          "verses": sum(c["verses"] for c in counts), "withEnglish": sum(c["withEnglish"] for c in counts)}
    return kandas, used_lines


# ── Mahabharata ───────────────────────────────────────────────────────────────────────────────────────────────────
ROMAN = re.compile(r"^SECTION ([IVXLCDM]+)(?:-([IVXLCDM]+))?$")


def roman(s):
    v = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    t = 0
    for a, b in zip(s, s[1:] + " "):
        t += -v[a] if b != " " and v[a] < v[b] else v[a]
    return t


def load_ganguli():
    text = ""
    for n in (15474, 15475, 15476, 15477):
        t = (RAW / f"ganguli/{n}.txt").read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n")
        s, e = t.find("*** START"), t.find("*** END")
        text += t[t.find("\n", s) + 1 : e] + "\n"
    lines = text.split("\n")
    parvas = {}
    book = None
    sec = None
    sub = None
    for i, raw in enumerate(lines):
        l = raw.strip()
        m = re.match(r"^BOOK (\d+)$", l)
        if m:
            book = int(m.group(1)); sec = None; sub = None
            parvas.setdefault(book, [])
            continue
        if book is None:
            continue
        m = ROMAN.match(l)
        arabic = re.match(r"^(\d+)$", l) if book in (8, 9, 10, 11, 16, 17, 18) else None
        if m or arabic:
            n = roman(m.group(1)) if m else int(arabic.group(1))
            n2 = roman(m.group(2)) if m and m.group(2) else n
            sec = {"n": n, "to": n2, "sub": sub, "lines": []}
            parvas[book].append(sec)
            continue
        m = re.match(r"^\(([A-Z][^()]{2,60} Parva)\)$", l)
        if m and (sec is None or len([x for x in sec["lines"] if x.strip()]) < 3):
            sub = m.group(1)
            if sec is not None:
                sec["sub"] = sub
            continue
        if sec is not None:
            sec["lines"].append(raw.rstrip())
    out = {}
    for b, secs in parvas.items():
        res = []
        for s in secs:
            body = "\n".join(s["lines"]).strip()
            # Drop the next book's front matter that can trail the last section.
            body = re.split(r"\n\s*(?:THE MAHABHARATA|End of (?:the )?[A-Z][a-z]+ Parva)", body)[0].strip()
            paras = [re.sub(r"\s+", " ", re.sub(r"\[\d+\]", "", p)).strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
            paras = [p for p in paras if not re.match(r"^(Translated into English|by$|Kisari Mohan Ganguli|\[\d{4})", p)]
            res.append({"n": s["n"], "to": s["to"], "sub": s["sub"], "paras": paras})
        out[b] = res
    return out


def build_mahabharata(report):
    """Ganguli's sections, in order. Itihasa's Mahabharata lines are shuffled (line 50,001 is Drona Parva, 50,003
    Karna Parva), so they cannot be put back in place and are not used."""
    ganguli = load_ganguli()
    out, counts = [], []
    for b in range(1, 19):
        secs = [{"n": s["n"], **({"to": s["to"]} if s["to"] != s["n"] else {}), "sub": s["sub"], "paras": s["paras"]} for s in ganguli[b]]
        nums = [s["n"] for s in secs]
        last = max((s.get("to") or s["n"]) for s in secs)
        covered = {k for s in secs for k in range(s["n"], (s.get("to") or s["n"]) + 1)}
        order_ok = nums == sorted(nums)
        out.append({"parva": b, "title": PARVAS_EN[b - 1], "titleSa": PARVAS_SA[b - 1], "sections": secs})
        counts.append({"parva": b, "title": PARVAS_EN[b - 1], "sections": len(secs), "lastNumber": last,
                       "missingNumbers": sorted(set(range(1, last + 1)) - covered), "inOrder": order_ok,
                       "words": sum(len(p.split()) for s in secs for p in s["paras"]),
                       "shortSections": [s["n"] for s in secs if sum(len(p.split()) for p in s["paras"]) < 60]})
    report["mahabharata"] = {"sections": sum(c["sections"] for c in counts), "words": sum(c["words"] for c in counts), "parvas": counts}
    return out


# ── Mahabharata Sanskrit (Sanskrit Wikisource, CC BY-SA) ─────────────────────────────────────────────────────────
def strip_markup(s: str):
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = s.replace("'''", "").replace("''", "")
    return s


def parse_adhyaya(text: str, parva: int):
    """Verses of one Wikisource adhyaya page: [[verse number, text], ...]. Speaker lines (… उवाच) open the next verse."""
    body = re.sub(r"\{\{header.*?\}\}", "", text, flags=re.S)
    verses, pending = [], []
    ref = re.compile(r"(\d{1,2})-(\d{1,3})-(\d{1,3})([a-z]?)")
    if "<tr" in body:
        for verse, refs in re.findall(r"<tr>\s*<td>(.*?)<td>(.*?)</tr>", body, flags=re.S):
            v = strip_markup(verse).strip()
            r = ref.findall(refs)
            if not v or not r:
                continue
            if r[0][3] == "x":  # a speaker line
                pending.append(v)
                continue
            n = int(r[0][2])
            lines = pending + [re.sub(r"[ \t]+", " ", l).strip() for l in v.split("\n") if l.strip()]
            pending = []
            if verses and verses[-1][0] == n:
                verses[-1][1] += "\n" + "\n".join(lines)
            else:
                verses.append([n, "\n".join(lines)])
        return verses
    m = re.search(r"<poem>(.*?)(?:</poem>|$)", body, flags=re.S)
    if not m:
        return verses
    # Wikisource editors mark verse ends in several ways: "\t1-3-1", "।।5-16-1", "\t8", "॥१॥", "।। 1 ।।". A trailing
    # "a" marks the first half of a verse, "x" a speaker line. The verse number is taken as written.
    deva = str.maketrans("०१२३४५६७८९", "0123456789")
    full_ref = re.compile(r"\s*(\d{1,2})-(\d{1,3})-(\d{1,3})([a-z]?)\s*(?:।।|॥|।)?\s*$")
    danda_num = re.compile(r"\s*(?:॥|।।)\s*([०-९0-9]{1,3})\s*(?:॥|।।)?\s*$")
    tab_num = re.compile(r"\t\s*(\d{1,3})(x?)\s*$")

    def close(n, text_):
        if verses and verses[-1][0] == n:
            verses[-1][1] += "\n" + text_
        elif text_:
            verses.append([n, text_])

    for raw in strip_markup(m.group(1)).split("\n"):
        if not raw.strip():
            continue
        r1, r2, r3 = full_ref.search(raw), danda_num.search(raw), tab_num.search(raw)
        if r1:
            line = re.sub(r"[ \t]+", " ", raw[: r1.start()]).strip()
            if line:
                pending.append(line)
            if r1.group(4) in ("x", "a"):
                continue
            n = int(r1.group(3))
        elif r2:
            line = re.sub(r"[ \t]+", " ", raw[: r2.start()]).strip()
            pending.append(line + " ॥")
            n = int(r2.group(1).translate(deva))
        elif r3:
            line = re.sub(r"[ \t]+", " ", raw[: r3.start()]).strip()
            if line:
                pending.append(line)
            if r3.group(2) == "x":
                continue
            n = int(r3.group(1))
        else:
            pending.append(re.sub(r"[ \t]+", " ", raw).strip())
            continue
        close(n, "\n".join(x for x in pending if x))
        pending = []
    return verses


DEV2LAT = {**{c: v for c, v in zip("अआइईउऊऋॠएऐओऔ", ["a", "a", "i", "i", "u", "u", "ri", "ri", "e", "ai", "o", "au"])},
           **{c: v for c, v in zip("ािीुूृॄेैोौ", ["a", "i", "i", "u", "u", "ri", "ri", "e", "ai", "o", "au"])},
           **{c: v for c, v in zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह",
                                   ["k", "kh", "g", "gh", "n", "ch", "chh", "j", "jh", "n", "t", "th", "d", "dh", "n", "t", "th", "d", "dh", "n",
                                    "p", "ph", "b", "bh", "m", "y", "r", "l", "v", "sh", "sh", "s", "h"])},
           "ं": "m", "ः": "h", "ँ": "n"}
CONS = set("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह")


def deva_latin(s: str):
    out = []
    for i, ch in enumerate(s):
        if ch == "्":
            if out and out[-1] == "a":
                out.pop()
            continue
        if ch in CONS:
            out.append(DEV2LAT[ch])
            nxt = s[i + 1] if i + 1 < len(s) else ""
            if not ("\u093e" <= nxt <= "\u094d" or nxt in "ृॄ"):
                out.append("a")
            continue
        if ch in "ािीुूृॄेैोौ" and out and out[-1] == "a":
            out.pop()
        out.append(DEV2LAT.get(ch, " "))
    return "".join(out)


def name_keys(latin: str):
    """Spelling-proof keys for names: no h, no doubled letters, first five letters of longer words."""
    keys = set()
    for w in re.findall(r"[a-z]{5,}", latin):
        w = re.sub(r"(.)\1+", r"\1", w.replace("h", "").replace("w", "v"))
        if len(w) >= 5:
            keys.add(w[:5])
    return keys


def link_sections(sections, adhyayas):
    """Needleman-Wunsch over one parva: Ganguli sections × Sanskrit adhyayas, scored by shared name keys."""
    S = [name_keys(fold(" ".join(s["paras"]))) for s in sections]
    A = [name_keys(deva_latin(" ".join(v for _, v in a["verses"]))) for a in adhyayas]
    df = collections.Counter(k for x in S + A for k in x)
    n = len(S) + len(A)
    idf = {k: math.log(n / c) for k, c in df.items()}

    def sim(i, j):
        shared = S[i] & A[j]
        if not shared:
            return 0.0
        return sum(idf[k] for k in shared) / math.sqrt(sum(idf[k] for k in S[i]) * sum(idf[k] for k in A[j]) + 1e-9)

    I, J = len(S), len(A)
    gap = -0.05
    D = [[0.0] * (J + 1) for _ in range(I + 1)]
    B = [[0] * (J + 1) for _ in range(I + 1)]
    for i in range(1, I + 1):
        D[i][0], B[i][0] = D[i - 1][0] + gap, 1
    for j in range(1, J + 1):
        D[0][j], B[0][j] = D[0][j - 1] + gap, 2
    for i in range(1, I + 1):
        for j in range(1, J + 1):
            m = D[i - 1][j - 1] + sim(i - 1, j - 1)
            u = D[i - 1][j] + gap
            l = D[i][j - 1] + gap
            D[i][j], B[i][j] = max((m, 0), (u, 1), (l, 2))
    i, j, pairs = I, J, {}
    while i > 0 and j > 0:
        if B[i][j] == 0:
            pairs[i - 1] = (j - 1, sim(i - 1, j - 1))
            i, j = i - 1, j - 1
        elif B[i][j] == 1:
            i -= 1
        else:
            j -= 1
    return pairs


def clean_sa(v: str):
    """Leftovers in Wikisource verse text: links, verse numbers after the danda, ASCII bars for dandas."""
    v = re.sub(r"\[https?://\S+\s*([^\]]*)\]", r"\1", v)
    v = re.sub(r"https?://\S+", "", v)
    v = v.replace("||", "॥").replace("|", "।")
    v = re.sub(r"\s*(?:।।|॥)\s*[0-9०-९]+[a-z]?\s*(?:।।|॥)?\s*$", " ॥", v, flags=re.M)
    v = re.sub(r"(?<=[।॥])\s*[0-9]+[a-z]?\s*$", "", v, flags=re.M)
    v = re.sub(r"\s*\d{1,2}-\d{1,3}-\d{1,3}[a-z]?", "", v)
    v = re.sub(r"[A-Za-z0-9]+", "", v)  # scanner and markup leftovers; the Sanskrit itself is all Devanagari
    v = re.sub(r"[ \t]+", " ", v)
    return "\n".join(l.strip() for l in v.split("\n") if l.strip())


def build_mahabharata_sa(parvas, report):
    pages = json.loads((RAW / "wikisource/mahabharata-pages.json").read_text())
    by_parva = collections.defaultdict(list)
    for title, text in pages.items():
        m = re.match(r"^महाभारतम्-(\d\d)-[^-]+-(\d+)$", title)
        b, n = int(m.group(1)), int(m.group(2))
        by_parva[b].append({"n": n, "verses": [[k, clean_sa(v)] for k, v in parse_adhyaya(text or "", b) if clean_sa(v)]})
    out, counts = [], []
    for p in parvas:
        b = p["parva"]
        adh = sorted(by_parva[b], key=lambda a: a["n"])
        pairs = link_sections(p["sections"], adh)
        linked = 0
        last = None
        for i, s in enumerate(p["sections"]):
            if i in pairs:
                last = adh[pairs[i][0]]["n"]
                linked += 1
            if last is not None:
                s["sa"] = last  # closest Sanskrit chapter (sections the linker skipped take the one before)
        out.append({"parva": b, "title": p["title"], "titleSa": p["titleSa"], "adhyayas": adh})
        nums = [a["n"] for a in adh]
        counts.append({"parva": b, "adhyayas": len(adh), "verses": sum(len(a["verses"]) for a in adh),
                       "emptyAdhyayas": [a["n"] for a in adh if not a["verses"]],
                       "missingNumbers": sorted(set(range(1, max(nums) + 1)) - set(nums)) if nums else [],
                       "sectionsLinked": linked, "sections": len(p["sections"])})
    report["mahabharataSanskrit"] = {"adhyayas": sum(c["adhyayas"] for c in counts), "verses": sum(c["verses"] for c in counts), "parvas": counts}
    return out


def write(path: pathlib.Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16], path.stat().st_size


def main():
    report = {}
    itihasa = load_itihasa()
    kandas, used = build_ramayana(itihasa, report)
    parvas = build_mahabharata(report)
    sanskrit = build_mahabharata_sa(parvas, report)
    index = {"version": 1, "ramayana": [], "mahabharata": []}
    for k in kandas:
        h, size = write(OUT / f"ramayana/{k['kanda']}.json", k)
        index["ramayana"].append({"kanda": k["kanda"], "title": k["title"], "titleSa": k["titleSa"], "file": f"ramayana/{k['kanda']}.json",
                                  "hash": h, "bytes": size, "sargas": [len(s["verses"]) for s in k["sargas"]]})
    for p in parvas:
        h, size = write(OUT / f"mahabharata/{p['parva']:02d}.json", p)
        index["mahabharata"].append({"parva": p["parva"], "title": p["title"], "titleSa": p["titleSa"], "file": f"mahabharata/{p['parva']:02d}.json",
                                     "hash": h, "bytes": size,
                                     "sections": [{"n": s["n"], "sub": s["sub"]} for s in p["sections"]]})
    for sp in sanskrit:
        h, size = write(OUT / f"mahabharata/sa/{sp['parva']:02d}.json", sp)
        index["mahabharata"][sp["parva"] - 1]["sanskrit"] = {"file": f"mahabharata/sa/{sp['parva']:02d}.json", "hash": h, "bytes": size,
                                                            "adhyayas": [[a["n"], len(a["verses"])] for a in sp["adhyayas"]]}
    for i, p in enumerate(parvas):
        index["mahabharata"][i]["sections"] = [{"n": s["n"], "sub": s["sub"], **({"sa": s["sa"]} if "sa" in s else {})} for s in p["sections"]]
        index["mahabharata"][i]["hash"], index["mahabharata"][i]["bytes"] = write(OUT / f"mahabharata/{p['parva']:02d}.json", p)
    write(OUT / "index.json", index)
    (OUT / "quality").mkdir(parents=True, exist_ok=True)
    (OUT / "quality/report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=1)[:6000])


if __name__ == "__main__":
    main()
