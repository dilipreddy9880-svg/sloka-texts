# Sloka texts: Valmiki Ramayana and Mahabharata

Open data used by the Sloka app, built from free sources and kept here so the app does not depend on anyone else's
copy staying online. Every file the app reads is plain JSON in this repository; the original downloads are kept,
compressed, in `sources/`.

## What is here

| Path | Contents |
|---|---|
| `index.json` | Table of contents for both epics (titles, file names, verse and section counts, a hash per file). The app reads this first. |
| `ramayana/1.json` … `7.json` | Valmiki Ramayana, one file per kanda: every shloka in Sanskrit (Devanagari), numbered kanda.sarga.shloka, with M. N. Dutt's English where it could be matched. |
| `mahabharata/01.json` … `18.json` | Mahabharata, one file per parva: K. M. Ganguli's complete English prose, section by section, with the sub-parva name and the closest Sanskrit adhyaya (`sa`). |
| `mahabharata/sa/01.json` … `18.json` | Mahabharata Sanskrit, one file per parva: every adhyaya, verse by verse. |
| `quality/report.json` | Counts and checks from the last build. |
| `sources/` | The original downloads, gzip-compressed, with their own licence files. |
| `tools/build_epics.py` | The script that turns `sources/` into everything above. |

### File shapes

```
ramayana/<k>.json      { kanda, title, titleSa, sargas: [ { n, verses: [ [shloka, sanskrit, english | null] ] } ] }
mahabharata/<p>.json   { parva, title, titleSa, sections: [ { n, to?, sub, sa?, paras: [ english paragraph ] } ] }
mahabharata/sa/<p>.json{ parva, title, titleSa, adhyayas: [ { n, verses: [ [verse, sanskrit] ] } ] }
```

## Sources

| Text | Source | Licence |
|---|---|---|
| Ramayana Sanskrit and numbering | [DharmicData](https://github.com/bhavykhatri/DharmicData) `ValmikiRamayana/` (credits [Ramayana_Book](https://github.com/svenkatreddy/Ramayana_Book)) | Open Database License 1.0 |
| Ramayana English | M. N. Dutt, *The Ramayana* (Calcutta, 1891–1894), as extracted in the [Itihasa corpus](https://github.com/rahular/itihasa) | Public domain (published 1890s) |
| Mahabharata English | K. M. Ganguli, *The Mahabharata* (1883–1896), [Project Gutenberg](https://www.gutenberg.org/ebooks/15474) eBooks 15474–15477 | Public domain |
| Mahabharata Sanskrit | [Sanskrit Wikisource](https://sa.wikisource.org/wiki/महाभारतम्), pages `महाभारतम्-NN-…-NNN`, from the 2026-11-01 dump | CC BY-SA 4.0 |

Deliberately **not** used:

- The English and word meanings inside DharmicData's Ramayana files. They come from the IIT Kanpur / Rashtriya Sanskrit
  Vidyapeetham translation, which no open licence covers.
- The BORI Critical Edition of the Mahabharata (also in DharmicData). BORI holds its copyright and asks that copies
  not be passed on.
- Itihasa's Mahabharata lines: they are shuffled, so they cannot be put back in order.

## Quality (build of 2026-12-02)

- **Ramayana:** 7 kandas, 648 sargas, 23,592 shlokas, no gaps in the numbering. Dutt's English matched to **14,856
  shlokas (63%)**. The rest show the Sanskrit alone: Itihasa holds about 83% of Dutt's verses, and Dutt's edition
  divides or words some verses differently. Matches were checked by sample against the Sanskrit. Dutt's scan errors
  (ş, ņ, ă …) were corrected and his footnotes removed.
- **Mahabharata English:** all 18 parvas, 2,107 sections, about 2.54 million words, in order. Section numbers
  absent from the source itself: Adi 177, Sabha 67, Drona 54, 55, 189, Shanti 364 (Ganguli's numbering skips them).
- **Mahabharata Sanskrit:** 2,311 adhyayas, 95,152 verses. Three adhyayas are empty on Wikisource (Vana 202,
  Udyoga 116, Shanti 290). Wikisource's numbering follows a southern/vulgate edition, so it differs from Ganguli's
  (for example Adi Parva: 260 adhyayas against 236 sections).
- **English ↔ Sanskrit links:** each Ganguli section points to its closest Sanskrit adhyaya, found by matching the
  names in both texts in reading order (2,059 of 2,107 linked directly, the rest take their neighbour's). Checks:
  Bhishma 25 → 25 (start of the Bhagavad Gita); Adi 63 (King Uparichara) → 64; Adi 123 (the Pandavas' births) → 132.
  The app labels these as the closest chapter, not an exact match.

## Rebuild

```
python3 tools/build_epics.py   # expects the sources unpacked as in the Sloka repo's data/epics/raw/
```

See `LICENSE.md` for what each part may be used for.
