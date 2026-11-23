#!/usr/bin/env python3
"""Replace evidence quotes that were copied from the Portuguese library ficha instead of the article (R-AI-13).
Inputs: batchN.json (rows to repair, with the full-text path) and batchN.out.json written by a subagent:
  [{"ref", "claim", "i", "quote", "quote_location", "finding_ok": bool, "finding": "<corrected, only if not ok>",
    "reason"}]
check  → every new quote must be a verbatim span of the article (full-text markdown, else Europe PMC abstract)
apply  → writes quote/quote_location (and a corrected finding) into claims.json, notes it in history, db.sync
  python3 fix_quotes.py check | apply"""
import json, os, re, sys, glob, unicodedata, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); REG = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, REG)
LIG = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl"}


def n(s):
    s = unicodedata.normalize("NFKC", s or "")
    for a, b in LIG.items():
        s = s.replace(a, b)
    s = re.sub(r"</?(?:i|b|sup|sub|em|strong|h4|p|span[^>]*)>", "", s); s = re.sub(r"[*_\\]", "", s)
    s = re.sub(r"\[\[?([^\]]*)\]?\]\([^)]*\)", r"[\1]", s)  # markdown links → their text
    s = re.sub(r"­\s*", "", s); s = re.sub(r"--\s*page\s*\d+\s*--", " ", s, flags=re.I)
    s = re.sub(r"[‐‑‒–—]", "-", s); s = re.sub(r"[“”]", '"', s); s = re.sub(r"[‘’]", "'", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def epmc(item):
    doi = item["ref"][4:]
    u = f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=DOI:%22{doi}%22&resultType=core&format=json"
    r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "scr-check"}), timeout=30))
    return " ".join((x.get("abstractText") or "") + " " + (x.get("title") or "") for x in r["resultList"]["result"])


def source(item):
    """Full text plus the Europe PMC abstract: some library markdowns are reworded copies of the abstract
    (LIPODIET, osp4.580), so a quote taken from the real abstract must also count."""
    txt = open(item["markdown"]).read() if item.get("markdown") and os.path.exists(item["markdown"]) else ""
    pdf = item.get("pdf") or os.path.expanduser("~/lipedema/pdfs/" + re.sub(r"[^0-9a-z]+", "_", item["ref"][4:].lower()) + ".pdf")
    if not txt and pdf and os.path.exists(pdf):  # no markdown in the library: read the PDF itself
        import subprocess
        txt = subprocess.run(["pdftotext", pdf, "-"], capture_output=True, text=True).stdout
    try:
        txt += "\n" + epmc(item)
    except Exception:
        pass
    return txt


# Ingestion errors found during the repair: the evidence row is taken out of the proposition but kept on the claim
# under `removed_evidence` with the reason (R-CLM-10: an ingestion error corrected by curation; nothing is lost).
REMOVE = {"doi:10.26779/2786-832x.2025.2.69":
          "case report of one man treated with liposuction, recorded as a systematic review; it does not bear on "
          "what guidelines and consensus statements recommend"}
# (claim, ref): reason — the paper is fine elsewhere, but not under this proposition (independent verifier)
REMOVE_ROWS = {
    ('SCR-LIP-000617', 'doi:10.3390/nu13020358'): 'four-week diet trial: change in FAS/fibromyalgia scores and EQ-5D VAS says nothing about pain frequency or severity versus matched groups',
    ('SCR-LIP-000622', 'doi:10.7759/cureus.87332'): 'One HLA-DQ2/DQ8-positive man in a case series of five men does not bear on HLA-DQ haplotype frequency in women with lipedema vs the general population.',
    ('SCR-LIP-000651', 'doi:10.4172/2161-1173.1000133'): 'Only a passing mention of lipedema in the conclusion; no lipedema outcome data, does not bear on the proposition',
    ('SCR-LIP-000665', 'doi:10.1177/02683555261451571'): 'Phlebology 2026 framework lists inflammation/lymphatic/adipose/ECM/rehabilitation targets, no psychosocial support or psychological assessment; not a guideline',
    ('SCR-LIP-000738', 'doi:10.1007/s00330-022-09047-0'): 'No BMI-matched/obese controls and no discrimination analysis; segmentation method paper does not bear on the proposition.',
    ('SCR-LIP-000743', 'doi:10.1007/s00330-022-09047-0'): 'Uses DIXON water images only for tissue-volume segmentation; no analysis of subcutaneous fluid or lymphatic vessel patterns, nothing on lipo-lymphedema.',
    ('SCR-LIP-000773', 'doi:10.23736/s0392-9590.21.04604-6'): 'Review only lists mobility/function as management goals; no strength or mobility comparison, does not bear on proposition',
}
# No readable source at all (no markdown, no PDF, no Europe PMC, publisher blocks): the ficha paraphrase is NOT shown
# as a quote. The quote stays empty, the old text is kept in `quote_from_ficha` and the row is flagged needs_review.
NO_SOURCE_ROWS = {  # (claim, ref): the only text with these numbers is a translation, which is not the article
    ("SCR-LIP-000593", "doi:10.1097/prs.0000000000006280"): "the per-relative figures are only in a Portuguese translation (English full text paywalled)",
    ("SCR-LIP-000645", "doi:10.1097/prs.0000000000006280"): "the per-relative figures are only in a Portuguese translation (English full text paywalled)",
}
NO_SOURCE = {"doi:10.1007/3-540-28043-x_3": "book chapter (Cornely 2006); no accessible text",
             "doi:10.1007/3-540-28043-x_86": "book chapter (Cornely 2006); no accessible text (the library PDF under this DOI is another paper)"}


def nosource(r):
    return NO_SOURCE.get(r["ref"].lower()) or NO_SOURCE_ROWS.get((r["claim"], r["ref"].lower()))


def removal(r):
    return REMOVE.get(r["ref"].lower()) or REMOVE_ROWS.get((r["claim"], r["ref"].lower()))


def load():
    out = []
    for f in sorted(glob.glob(os.path.join(HERE, "batch[0-9][0-9].json"))):
        items = {x["ref"]: x for x in json.load(open(f))}
        o = f[:-5] + ".out.json"
        if not os.path.exists(o):
            print(f"missing {os.path.basename(o)}"); continue
        for r in json.load(open(o)):
            out.append((items.get(r["ref"]), r))
    return out


def main():
    cmd = sys.argv[1]
    rows, bad, cache = load(), 0, {}
    for item, r in rows:
        if item is None:
            print(f"✗ unknown ref {r['ref']}"); bad += 1; continue
        if r["ref"] not in cache:
            cache[r["ref"]] = n(source(item))
        if removal(r) or nosource(r):
            continue
        ok = bool(r.get("quote")) and n(r["quote"]) in cache[r["ref"]]
        if not ok:
            bad += 1; print(f"✗ {r['claim']} {r['ref']}: not verbatim: {(r.get('quote') or '')[:90]}")
    print(f"{len(rows)} rows, {bad} failing")
    if cmd != "apply":
        sys.exit(1 if bad else 0)
    if bad:
        sys.exit("fix the failing rows first")
    import loop, db
    cd = json.load(open(loop.CJSON)); C = {c["id"]: c for c in cd["claims"]}
    drop = []
    for item, r in rows:
        if removal(r):
            drop.append(r); continue
        c = C[r["claim"]]; e = c["evidence"][r["i"]]
        assert e["ref"] == r["ref"], (r["claim"], r["i"])
        what = "quote replaced by a verbatim span of the article (was the Portuguese library summary, R-AI-13)"
        e["quote_from_ficha"] = e.get("quote"); e["quote"] = r["quote"]
        if nosource(r):
            e["quote"] = ""; e["needs_review"] = True
            e.setdefault("_prov", {})["quote_source"] = "unavailable: " + nosource(r)
            what = "quote removed: it was the library summary and the article text is not accessible (R-AI-13)"
        if r.get("quote_location"):
            e["quote_location"] = r["quote_location"]
        if r.get("stance") and r["stance"] != e.get("stance"):  # curator correction, recorded below
            what += f"; stance {e.get('stance')}→{r['stance']} ({r.get('stance_reason', '')})"
            e["stance"] = r["stance"]
        if not r.get("finding_ok") and r.get("finding"):
            e["finding_before_quote_repair"] = e.get("finding"); e["finding"] = r["finding"]
            what += "; finding corrected against the article"
        if not nosource(r):
            e.setdefault("_prov", {})["quote_source"] = ("article_fulltext" if item.get("markdown") or item.get("pdf")
                                                         else "europepmc_abstract")
            v = e.setdefault("verification", {})  # the page shows a quote only when it is grounded (build_site.py)
            v.update({"quote_grounded": True, "quote_grounded_against": "article",
                      "quote_grounded_by": f"fix_quotes.py (deterministic substring of the article text), {loop.TODAY}"})
        c["updated"] = loop.TODAY
        c.setdefault("history", []).append({"date": loop.TODAY, "event": "provenance corrected",
                                            "detail": f"{r['ref']}: {what}"})
    from attach_findings import prop_grade
    for r in sorted(drop, key=lambda r: -r["i"]):  # highest index first, so earlier indices stay valid
        c = C[r["claim"]]; e = c["evidence"][r["i"]]
        assert e["ref"].lower() == r["ref"].lower(), (r["claim"], r["i"])
        c["evidence"].pop(r["i"])
        c.setdefault("removed_evidence", []).append({**e, "removed": loop.TODAY, "removed_reason": removal(r)})
        g = prop_grade(c["evidence"])
        if g:
            c["evidence_confidence"] = g
        c["updated"] = loop.TODAY
        c.setdefault("history", []).append({"date": loop.TODAY, "event": "evidence removed (ingestion error)",
                                            "detail": f"{r['ref']}: {removal(r)}"})
    json.dump(cd, open(loop.CJSON, "w"), ensure_ascii=False, indent=2)
    db.sync(verbose=False)
    print(f"✓ {len(rows) - len(drop)} quotes written, {len(drop)} evidence row(s) removed + DB synced")


if __name__ == "__main__":
    main()
