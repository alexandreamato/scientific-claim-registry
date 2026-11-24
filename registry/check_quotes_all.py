#!/usr/bin/env python3
"""R-AI-13: is every active evidence quote still verbatim in the article?

The library re-extracted 266 markdowns on 2026-11-23 (Marker numbers lost: `< 05` for `< 0.5`; symbol fonts
without Unicode: `0.140.03` for `0.14 ± 0.03`). A quote grounded against the OLD markdown may carry that
corruption and no longer match the article text. This re-checks every active quote against the current
markdown, then the PDF (pdftotext), then the Europe PMC abstract, with the same normalisation as the
staging checkers. A failing quote is also looked up in the archived markdowns (`markdown/_marker_numeros/`,
`markdown/_glifos/`) so the cause is visible. Read-only; writes a JSON report.

  python3 check_quotes_all.py [--out FILE]
"""
import argparse, json, os, sqlite3, subprocess, sys, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIB = Path.home() / "lipedema"
sys.path.insert(0, str(HERE))
from audit_quotes import n  # noqa: E402  (same normalisation as check_staged.py / fix_quotes.py)

_cache = {}


def text_of(path):
    if path not in _cache:
        p = Path(path)
        if not p.is_file():
            _cache[path] = ""
        elif p.suffix == ".pdf":
            _cache[path] = n(subprocess.run(["pdftotext", str(p), "-"], capture_output=True,
                                            text=True, errors="ignore").stdout)
        else:
            _cache[path] = n(p.read_text(errors="ignore"))
    return _cache[path]


def epmc(ref):
    """`ref` is a DOI, or `PMID:<n>` for papers without one."""
    key = "epmc:" + ref
    if key not in _cache:
        q = (f"EXT_ID:{ref[5:]}%20AND%20SRC:MED" if ref.upper().startswith("PMID:") else f"DOI:%22{ref}%22")
        u = f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query={q}&resultType=core&format=json"
        # Europe PMC drops requests now and then; a failed call must not read as "quote absent"
        # (2026-11-24: 27 false fails in one run). Retry, and mark a call that never answered as None.
        _cache[key] = None
        for wait in (0, 3, 10, 30):
            time.sleep(wait)
            try:
                r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "scr-check"}),
                                                     timeout=30))
                _cache[key] = n(" ".join((x.get("abstractText") or "") + " " + (x.get("title") or "")
                                         for x in r["resultList"]["result"]))
                break
            except Exception:
                pass
    return _cache[key]


def main():
    ap = argparse.ArgumentParser()
    import datetime
    ap.add_argument("--out", default=str(HERE / "consolidation" / f"quote_recheck_{datetime.date.today().isoformat()}.json"))
    a = ap.parse_args()
    db = sqlite3.connect(f"file:{LIB/'artigos.db'}?mode=ro", uri=True)
    lib = {}
    for doi, md, pdf in db.execute("SELECT lower(doi), fonte_markdown, coalesce(local_pdf_path, pdf_path) "
                                   "FROM articles WHERE doi IS NOT NULL AND doi<>''"):
        lib.setdefault(doi, []).append((md, pdf))
    claims = json.load(open(HERE / "claims.json"))
    claims = claims if isinstance(claims, list) else claims.get("claims", claims)
    stats = {"rows": 0, "md": 0, "pdf": 0, "epmc": 0, "md_pm_as_dash": 0, "fail": 0, "no_quote": 0,
             "epmc_unreachable": 0}
    fails = []
    for c in claims:
        if c.get("status") in ("superseded", "retired"):
            continue
        for i, e in enumerate(c.get("evidence", [])):
            q = e.get("quote")
            if not q:
                stats["no_quote"] += 1
                continue
            stats["rows"] += 1
            nq = n(q)
            ref = (e.get("ref") or "").lower()
            doi = ref[4:] if ref.startswith("doi:") else None
            where = None
            for md, pdf in lib.get(doi, []):
                if md and nq in text_of(str(LIB / md)):
                    where = "md"; break
                if pdf and nq in text_of(str(LIB / pdf)):
                    where = "pdf"; break
            ab = epmc(doi or ref.upper()) if not where and (doi or ref.startswith("pmid:")) else ""
            if ab and nq in ab:
                where = "epmc"
            if not where and "±" in nq:
                # Some symbol fonts (AdvPSSym in Liebert PDFs, SAGE 2026) encode ± as U+2013, so the extracted
                # text reads "4.6 – 1.8" where the page prints "4.6 ± 1.8" (checked on the rendered page).
                # Counted apart so the number of quotes resting on this equivalence stays visible.
                alt = nq.replace("±", "-")
                for md, pdf in lib.get(doi, []):
                    if (md and alt in text_of(str(LIB / md))) or (pdf and alt in text_of(str(LIB / pdf))):
                        where = "md_pm_as_dash"; break
            if ab is None:
                stats["epmc_unreachable"] += 1
            if where:
                stats[where] += 1
                continue
            stats["fail"] += 1
            archived = []
            for md, _ in lib.get(doi, []):
                if not md:
                    continue
                p = LIB / md
                for sub in ("_marker_numeros", "_glifos"):
                    old = p.parent / sub / p.name
                    if old.is_file() and nq in text_of(str(old)):
                        archived.append(str(old.relative_to(LIB)))
            fails.append({"claim": c["id"], "i": i, "ref": e.get("ref"), "quote": q, "epmc_unreachable": ab is None,
                          "in_archived_markdown": archived,
                          "markdown": [md for md, _ in lib.get(doi, [])]})
    json.dump({"stats": stats, "fails": fails}, open(a.out, "w"), ensure_ascii=False, indent=1)
    print(stats)
    arch = sum(1 for f in fails if f["in_archived_markdown"])
    unr = sum(1 for f in fails if f["epmc_unreachable"])
    print(f"failing: {len(fails)} · of which only in an archived (pre-repair) markdown: {arch}"
          f" · Europe PMC never answered: {unr}")
    print("report:", a.out)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
