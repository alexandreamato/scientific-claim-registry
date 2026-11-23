#!/usr/bin/env python3
"""Weekly contradiction sweep in the R-CLM-19 format, API mode (the cron has no session for subagents).

Replaces `loop.py` in the cron. loop.py wrote one long single-paper claim per study and grounded the quote
against the curator's ficha; that is why the sweep was paused on 2026-11-22. This does what the subagent
pipeline (consolidation/attach_2026-11-22) does, with two different models through OpenRouter:

  retrieval (library + Europe PMC + contradiction-seeking, R-AI-12)  →  relevance (ingest.classify)
  → EXTRACT  (primary model, prompts/sweep_extract.md): stage rows against existing propositions
  → CHECK    (code): targets exist and are linked, new propositions ≤25 words and no digits,
               every quote verbatim in the SOURCE TEXT (article full text or Europe PMC abstract, never the ficha,
               R-AI-13 amended)
  → VERIFY   (a different model, prompts/sweep_verify.md): fidelity, stance, fit; fixes re-checked by code
  → attach_findings.py (only verified rows that passed the code check; grade capped by library + design)
  → recompile_agent.py api for the questions touched (checked answer, R-CLM-11/20)

Every staged file is kept under consolidation/sweep_<date>/ (audit trail).

  python3 sweep.py SQ-LIP-000012 [SQ-…] [--accept N] [--max N] [--commit]
Without --commit nothing is written to the registry (staged files are still saved for inspection).
"""
import argparse, datetime, json, os, re, sqlite3, subprocess, sys
from pathlib import Path

import ingest, loop
from audit_quotes import n as norm_text
from consolidate import NUMBER

HERE = Path(__file__).resolve().parent
LIB = Path.home() / "lipedema"
TODAY = datetime.date.today().isoformat()
OUT = HERE / "consolidation" / f"sweep_{TODAY}"
SYS_EXTRACT = (HERE / "prompts" / "sweep_extract.md").read_text()
SYS_VERIFY = (HERE / "prompts" / "sweep_verify.md").read_text()
MAX_SOURCE = 120_000  # characters of article text sent to each model
STANCES = ("supporting", "contradicting", "refines", "context")


def load():
    return json.load(open(loop.QJSON)), json.load(open(loop.CJSON))


def propositions_md(qd, by_id):
    out = []
    for q in qd["questions"]:
        out.append(f"## {q['id']} · {q['text']}")
        for l in q.get("claims", []):
            c = by_id.get(l["id"])
            if not c or c.get("status") in ("superseded", "retired"):
                continue
            out.append(f"- {c['id']} · {l['role']} · {c.get('evidence_confidence', '?')} · "
                       f"{len(c.get('evidence', []))} findings · {c['statement']}")
    return "\n".join(out)


def candidates(q, claims, n, from_year):
    """Same retrieval as loop.py: library + Europe PMC, always the contradiction-seeking pass, minus papers already
    under this question, excluded refs and banned authors."""
    by_id = {c["id"]: c for c in claims}
    arts = ingest.gather(q, ["library", "europepmc"], from_year, n)
    seen = {(a.get("doi") or "").lower() for a in arts if a.get("doi")}
    arts += [a for a in ingest.gather_contra(q, from_year, max(n, 10)) if (a.get("doi") or "").lower() not in seen]
    have = set()
    for l in q.get("claims", []):
        for e in by_id.get(l["id"], {}).get("evidence", []):
            have.add((e.get("ref") or "").lower())
    excl = ingest.excluded_set()
    out, dup = [], set()
    for a in arts:
        d = (a.get("doi") or "").lower()
        if not d or d in dup or f"doi:{d}" in have or d in excl or ingest.banned_author(a):
            continue
        dup.add(d); out.append(a)
    return out


def library_record(doi):
    db = sqlite3.connect(f"file:{LIB / 'artigos.db'}?mode=ro", uri=True); db.row_factory = sqlite3.Row
    r = db.execute("SELECT * FROM articles WHERE lower(doi)=?", (doi.lower(),)).fetchone()
    return dict(r) if r else None


def source_text(doi, art, rec):
    """The article, never the ficha: library markdown (or the PDF when there is none), plus the Europe PMC
    abstract. Returns (text, kind)."""
    parts, kind = [], "abstract"
    if rec:
        md = LIB / rec["fonte_markdown"] if rec.get("fonte_markdown") else None
        pdf = LIB / (rec.get("local_pdf_path") or rec.get("pdf_path") or "") if (rec.get("local_pdf_path") or rec.get("pdf_path")) else None
        if md and md.is_file() and md.stat().st_size > 3000:
            parts.append(md.read_text(errors="ignore")); kind = "fulltext"
        elif pdf and pdf.is_file():
            t = subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True, errors="ignore").stdout
            if len(t) > 3000:
                parts.append(t); kind = "fulltext"
    # A library candidate's `abstractText` is the curator's ficha summary (ingest._ficha_candidate), NOT the
    # article: using it would repeat the 565 ficha-sourced quotes of 2026-11-22. Only Europe PMC's abstract counts.
    ab = (art.get("abstractText") if art.get("source") == "europepmc" else None) \
        or (ingest.europepmc_by_doi(doi) or {}).get("abstractText") or ""
    if ab:
        parts.append("ABSTRACT (Europe PMC): " + ab)
    return "\n\n".join(parts), kind


CURATOR_FIELDS = ("titulo", "ano", "tipo_estudo", "grau_evidencia", "risco_vies", "n", "populacao",
                  "principais_resultados", "conclusao_autores", "limitacoes")


def user_message(q, props, doi, art, rec, src, kind):
    curator = {k: rec.get(k) for k in CURATOR_FIELDS} if rec else None
    meta = {"doi": doi, "title": art.get("title"), "authors": art.get("authorString") or art.get("authors"),
            "year": art.get("pubYear") or art.get("year"), "journal": art.get("journalTitle")}
    return (f"QUESTION being swept: {q['id']} · {q['text']}\n\nPROPOSITIONS:\n{props}\n\n"
            f"PAPER (metadata): {json.dumps(meta, ensure_ascii=False)}\n"
            f"LIBRARY RECORD (curator summary in Portuguese; ceiling for grade only, NEVER a quote source): "
            f"{json.dumps(curator, ensure_ascii=False) if curator else 'not in the library'}\n\n"
            f"SOURCE TEXT ({kind}):\n{src[:MAX_SOURCE]}")


REVIEWISH = {"review", "narrative_review", "expert_opinion", "editorial", "consensus"}
CITES = re.compile(r"\[\d+(?:[,–-]\s*\d+)*\]|\(\s*[A-Z][A-Za-z'-]+(?: et al\.?| and [A-Z][A-Za-z'-]+)?,? \d{4}[a-z]?\s*\)|\b[A-Z][a-z]+ et al\.")


def code_check(st, src_norm, C, Q):
    """Returns (row_errors: {index: [..]}, global_errors: [..])."""
    keys, gerr = {}, []
    design = (st.get("paper") or {}).get("study_design") or ""
    for np_ in st.get("new_propositions", []):
        s = np_.get("statement", "")
        keys[np_.get("key")] = np_
        if len(s.split()) > 25 or NUMBER.search(s): gerr.append(f"NEW format: {s}")
        if not np_.get("statement_pt"): gerr.append(f"NEW without statement_pt: {s}")
        if np_.get("qid") not in Q: gerr.append(f"NEW qid {np_.get('qid')}")
    rerr = {}
    for i, r in enumerate(st.get("rows", [])):
        e, t = [], r.get("target")
        if t in keys: pass
        elif t not in C: e.append(f"unknown target {t}")
        elif not any(l["id"] == t for l in Q.get(r.get("qid"), {}).get("claims", [])): e.append(f"{t} not linked to {r.get('qid')}")
        if r.get("stance") not in STANCES: e.append(f"stance {r.get('stance')}")
        if not r.get("quote") or norm_text(r["quote"]) not in src_norm: e.append("quote not verbatim in the source")
        if not r.get("finding"): e.append("no finding")
        # EXTRACT rule 7, enforced in code: a review's quote that cites another study is that study's finding,
        # not the review's (seen in the first live run: an aromatase claim quoted with "[48]").
        if design in REVIEWISH and CITES.search(r.get("quote") or ""):
            e.append("review quote cites another study (EXTRACT rule 7)")
        if e: rerr[i] = e
    return rerr, gerr


def stage(q, art, qd, cd, props, primary, verifier):
    doi = art["doi"]
    rec = library_record(doi)
    src, kind = source_text(doi, art, rec)
    if len(src) < 300:
        return None, "no readable source text"
    C = {c["id"]: c for c in cd["claims"]}; Q = {x["id"]: x for x in qd["questions"]}
    msg = user_message(q, props, doi, art, rec, src, kind)
    st = ingest._chat_json(SYS_EXTRACT, msg, model=primary)
    if not isinstance(st, dict):
        return None, "extract returned no JSON"
    if st.get("skip_reason") and not st.get("rows"):
        return st, "skip: " + st["skip_reason"]
    P = st.setdefault("paper", {})
    P["ref"] = f"DOI:{doi}"
    src_norm = norm_text(src)
    rerr, gerr = code_check(st, src_norm, C, Q)
    # independent verifier, different model, sees the source and the staged rows (not the primary's reasoning)
    vmsg = (msg + "\n\nSTAGED (to verify):\n" + json.dumps({k: st.get(k) for k in ("paper", "new_propositions", "rows")},
                                                          ensure_ascii=False)
            + ("\n\nCODE CHECK FAILURES (rows whose quote is not verbatim cannot be verified unless you replace the "
               "quote with a verbatim one): " + json.dumps(rerr) if rerr else ""))
    v = ingest._chat_json(SYS_VERIFY, vmsg, model=verifier)
    vrows = {x.get("index"): x for x in (v or {}).get("rows", []) if isinstance(x, dict)}
    for k, val in ((v or {}).get("paper") or {}).items():
        if k in ("study_design", "n", "grade", "authors") and val not in (None, ""):
            P[k] = val
    for vp in (v or {}).get("new_propositions", []) or []:
        tgt = next((x for x in st.get("new_propositions", []) if x.get("key") == vp.get("key")), None)
        if tgt and vp.get("statement"): tgt["statement"] = vp["statement"]
        if tgt and vp.get("statement_pt"): tgt["statement_pt"] = vp["statement_pt"]
        if tgt and vp.get("ok") is False: tgt["_rejected"] = vp.get("reason", "")
    for i, r in enumerate(st.get("rows", [])):
        x = vrows.get(i, {})
        for k, val in (x.get("fix") or {}).items():
            if k in ("finding", "stance", "quote", "target") and val:
                r[k] = val
        r["verification"] = {"method": "two-model (API)", "primary_model": ingest.model_label(primary),
                             "verifier_model": ingest.model_label(verifier), "date": TODAY,
                             "quote_grounded": x.get("quote_grounded"), "faithful": x.get("faithful"),
                             "stance_agreed": x.get("stance_agreed"), "verifier_stance": x.get("verifier_stance"),
                             "verdict": x.get("verdict", "rejected"), "reason": x.get("reason", "no verifier verdict")}
    # rows that point to a rejected new proposition are dropped; then the code check runs again on the fixed rows
    bad_keys = {x["key"] for x in st.get("new_propositions", []) if x.get("_rejected")}
    st["new_propositions"] = [x for x in st.get("new_propositions", []) if not x.get("_rejected")]
    rerr, gerr = code_check(st, src_norm, C, Q)
    for i, r in enumerate(st.get("rows", [])):
        if r.get("target") in bad_keys:
            rerr.setdefault(i, []).append("new proposition rejected by verifier")
        if i in rerr:
            r["verification"]["verdict"] = "rejected"
            r["verification"]["reason"] += " | code check: " + "; ".join(rerr[i])
    st["source_kind"] = kind
    if gerr:
        st["global_errors"] = gerr
    return st, None


def slug(doi):
    return re.sub(r"[^0-9a-z]+", "_", doi.lower()).strip("_")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("qids", nargs="+")
    ap.add_argument("--accept", type=int, default=4, help="papers attached per question (max)")
    ap.add_argument("--max", type=int, default=12, help="retrieval size per source")
    ap.add_argument("--since-years", type=int, default=3)
    ap.add_argument("--commit", action="store_true")
    ap.add_argument("--doi", help="stage only this paper (testing); skips retrieval and relevance")
    a = ap.parse_args()
    if not ingest.provider():
        sys.exit("No LLM key: the sweep needs OpenRouter (see ingest._openrouter_key).")
    primary, verifier = ingest.model_name(), ingest.verify_model_name()
    if primary == verifier:
        sys.exit(f"primary and verifier are the same model ({primary}); R-AI-14 needs two.")
    OUT.mkdir(parents=True, exist_ok=True)
    from_year = datetime.date.today().year - a.since_years
    touched, failed = set(), False
    for qid in a.qids:
        qd, cd = load()
        q = next((x for x in qd["questions"] if x["id"] == qid), None)
        if not q:
            print(f"{qid}: not found"); failed = True; continue
        by_id = {c["id"]: c for c in cd["claims"]}
        props = propositions_md(qd, by_id)
        cands = ([{"doi": a.doi, "source": "manual", **(ingest.europepmc_by_doi(a.doi) or {})}] if a.doi
                 else candidates(q, cd["claims"], a.max, from_year))
        print(f"{qid}: {len(cands)} candidate(s) not yet under this question · primary {primary} · verifier {verifier}")
        attached = 0
        for art in cands:
            if attached >= a.accept:
                break
            cl = {"relevant": True} if a.doi else ingest.classify(q, art)
            if not cl.get("relevant"):
                print(f"  · not relevant  {(art.get('title') or '')[:70]}"); continue
            if not loop.verify_ref(art["doi"], None):
                print(f"  ⚠ DOI does not resolve: {art['doi']}"); continue
            qd, cd = load()  # attach_findings may have changed the registry since
            st, why = stage(q, art, qd, cd, propositions_md(qd, {c["id"]: c for c in cd["claims"]}), primary, verifier)
            path = OUT / f"{qid}__{slug(art['doi'])}.json"
            if st is not None:
                json.dump(st, open(path, "w"), ensure_ascii=False, indent=1)
            if why:
                print(f"  · {art['doi']}: {why}"); continue
            ok = [r for r in st.get("rows", []) if r["verification"]["verdict"] == "verified"]
            print(f"  {art['doi']}: {len(ok)}/{len(st.get('rows', []))} row(s) verified")
            if not ok:
                continue
            if a.commit:
                r = subprocess.run([sys.executable, str(HERE / "attach_findings.py"), str(path), "--commit"],
                                   capture_output=True, text=True, cwd=HERE)
                print("    " + r.stdout.strip().replace("\n", "\n    "))
                if r.returncode != 0:
                    print(f"    ⚠ attach_findings failed: {r.stderr.strip()[-300:]}"); failed = True; continue
                for line in r.stdout.splitlines():
                    if line.startswith("✓ written") and "recompile:" in line:
                        touched |= {x.strip() for x in line.split("recompile:")[1].split(",") if x.strip()}
            attached += 1
    if a.commit and touched:
        print(f"recompile: {', '.join(sorted(touched))}")
        r = subprocess.run([sys.executable, str(HERE / "recompile_agent.py"), "api", "--since", TODAY, *sorted(touched)],
                           cwd=HERE)
        failed |= r.returncode != 0
    elif not a.commit:
        print(f"(dry run: staged files in {OUT}; nothing written to the registry)")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
