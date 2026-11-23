#!/usr/bin/env python3
"""R-AI-13 audit: an evidence `quote` must come from the article, never from the curator's library ficha.
Until 2026-11-22 the legacy loop grounded quotes against the library candidate's text, which IS the Portuguese
ficha, so 128 "verbatim" quotes were the curator's paraphrase. This flags any active quote that appears in the
paper's ficha but not in its full text (markdown or PDF). Read-only; prints the rows and exits 1 if any.
  python3 audit_quotes.py"""
import json, os, re, glob, sys, subprocess, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.expanduser("~/lipedema")


LIG = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl"}


def n(s):  # same normalisation as the staging checkers (check_staged.py, fix_quotes.py)
    s = unicodedata.normalize("NFKC", s or "")
    for a, b in LIG.items():
        s = s.replace(a, b)
    s = re.sub(r"</?(?:i|b|sup|sub|em|strong|h4|p|span[^>]*)>", "", s); s = re.sub(r"[*_\\]", "", s)
    s = re.sub(r"\[\[?([^\]]*)\]?\]\([^)]*\)", r"[\1]", s)
    s = re.sub(r"\u00ad\s*", "", s); s = re.sub(r"--\s*page\s*\d+\s*--", " ", s, flags=re.I)
    s = re.sub(r"[‐‑‒–—]", "-", s); s = re.sub(r"[“”]", '"', s); s = re.sub(r"[‘’]", "'", s)
    s = re.sub(r"\s+", " ", s)  # collapse first: a hyphen before a NEWLINE ("dis-\nease") must join too
    s = re.sub(r"(\w)- (\w)", r"\1\2", s)  # line-break hyphenation ("dis- tress")
    return s.strip().lower()


def flat(x):
    if isinstance(x, dict): return " ".join(flat(v) for v in x.values())
    if isinstance(x, list): return " ".join(flat(v) for v in x)
    return str(x or "")


def main():
    fichas = {}
    for f in glob.glob(os.path.join(LIB, "*", "fichas", "*.json")):
        try:
            d = json.load(open(f))
        except Exception:
            continue
        if d.get("doi"):
            fichas[d["doi"].strip().lower()] = f
    bad = []
    for c in json.load(open(os.path.join(HERE, "claims.json")))["claims"]:
        if c.get("status") in ("superseded", "retired"):
            continue
        for e in c.get("evidence", []):
            q, ref = e.get("quote") or "", (e.get("ref") or "")
            f = fichas.get(ref[4:].lower()) if ref.upper().startswith("DOI:") else None
            if len(q) < 30 or not f:
                continue
            if (e.get("_prov") or {}).get("quote_source") in ("article_fulltext", "europepmc_abstract"):
                continue  # already checked verbatim against the article (or its Europe PMC abstract) by fix_quotes.py
            fic = n(flat({k: v for k, v in json.load(open(f)).items() if k != "resumo_oficial"}))
            if n(q) not in fic:
                continue
            md = os.path.join(os.path.dirname(os.path.dirname(f)), "markdown", os.path.basename(f)[:-5] + ".md")
            txt = open(md).read() if os.path.exists(md) else ""
            pdfs = [os.path.join(LIB, "pdfs", re.sub(r"[^0-9a-z]+", "_", ref[4:].lower()) + ".pdf"),
                    os.path.join(LIB, "pdfs", re.sub(r"[^0-9a-z-]+", "_", ref[4:].lower()) + ".pdf")]
            pdf = next((x for x in pdfs if os.path.exists(x)), None)
            if not txt and pdf:
                txt = subprocess.run(["pdftotext", pdf, "-"], capture_output=True, text=True).stdout
            if n(q) not in n(txt):
                bad.append((c["id"], ref, q[:80]))
    for b in bad:
        print("  ✗", *b)
    print(f"quote audit: {len(bad)} quote(s) taken from the library ficha, not the article")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
