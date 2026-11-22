#!/usr/bin/env python3
"""Deterministic pre-check of staged/*.json before the verifier: format, targets, verbatim quotes."""
import json, os, re, sys, glob, unicodedata, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); REG = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, REG)
from consolidate import NUMBER
C = {c["id"]: c for c in json.load(open(os.path.join(REG, "claims.json")))["claims"]}
Q = {q["id"]: q for q in json.load(open(os.path.join(REG, "questions.json")))["questions"]}
LIG = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl"}
def n(s):
    s = unicodedata.normalize("NFKC", s or "")
    for a, b in LIG.items(): s = s.replace(a, b)
    s = re.sub(r"</?(?:i|b|sup|sub|em|strong|h4|p)>", "", s); s = re.sub(r"[*_]", "", s)
    s = re.sub(r"\u00ad\s*", "", s); s = re.sub(r"--\s*page\s*\d+\s*--", " ", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip().lower()
def source(p):
    if p.get("fulltext_markdown"): return open(p["fulltext_markdown"]).read()
    doi = p["doi"]; u = f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=DOI:{doi}&resultType=core&format=json"
    r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "scr-check"}), timeout=30))
    return " ".join((x.get("abstractText") or "") + " " + (x.get("title") or "") for x in r["resultList"]["result"])
bad = 0
for f in sorted(glob.glob(os.path.join(HERE, "staged", "*.json"))):
    slug = os.path.basename(f)[:-5]; st = json.load(open(f)); P = st["paper"]
    pin = json.load(open(os.path.join(HERE, "papers", slug + ".json")))
    src = n(source(pin)); errs = []
    if P["ref"].lower() != "doi:" + pin["doi"].lower(): errs.append(f"ref {P['ref']} != {pin['doi']}")
    if pin.get("supersedes") != P.get("supersedes"): errs.append("supersedes mismatch")
    keys = {}
    for np_ in st.get("new_propositions", []):
        s = np_["statement"]; keys[np_["key"]] = np_
        if len(s.split()) > 25 or NUMBER.search(s): errs.append(f"NEW format: {s}")
        if not np_.get("statement_pt"): errs.append("NEW without statement_pt")
        if np_["qid"] not in Q: errs.append(f"NEW qid {np_['qid']}")
    for r in st.get("rows", []):
        t = r["target"]
        if t in keys: pass
        elif t not in C: errs.append(f"unknown target {t}")
        elif not any(l["id"] == t for l in Q.get(r["qid"], {}).get("claims", [])): errs.append(f"{t} not linked to {r['qid']}")
        if r["stance"] not in ("supporting", "contradicting", "refines", "context"): errs.append(f"stance {r['stance']}")
        if n(r["quote"]) not in src: errs.append(f"quote not verbatim [{t}]: {r['quote'][:80]}")
    if not st.get("rows") and not st.get("skip_reason"): errs.append("no rows and no skip_reason")
    bad += bool(errs)
    print(("✗ " if errs else "✓ ") + slug, f"rows={len(st.get('rows', []))} new={len(keys)}", *("\n    " + e for e in errs))
sys.exit(1 if bad else 0)
