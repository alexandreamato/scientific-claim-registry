#!/usr/bin/env python3
"""Recalibrate evidence grades and knowledge states (R-CLM-20, R-CLM-21). Only ever LOWERS.
- Each evidence grade is capped by its study design (loop._DESIGN_MAX, single source): GRADE starts observational
  evidence at low, and a review/meta-analysis is only as certain as what it pools. An evidence row with a written
  `grade_upgrade` reason is exempt.
- An RCT is capped one level by serious risk of bias (pilot without blinding, secondary/exploratory analysis):
  RCT_CAP below, each with its reason (from the library ficha).
- DESIGN_FIX corrects a mislabelled design (a case report or a book chapter filed as "review").
- The proposition's grade is recomputed with R-CLM-11 (attach_findings.prop_grade).
- R-CLM-21: a proposition backed by fewer than two independent studies is never above `emerging`.
Every change is written to the claim's history. Prints the questions to recompile.
  python3 fix_grades.py            # report
  python3 fix_grades.py --fix      # apply (claims.json + db.sync)"""
import json, os, sys
import db, loop
from attach_findings import prop_grade

HERE = os.path.dirname(os.path.abspath(__file__))
CF = os.path.join(HERE, "claims.json")
QF = os.path.join(HERE, "questions.json")
FIX = "--fix" in sys.argv
TODAY = loop.TODAY
RANK = {"very_low": 0, "low": 1, "moderate": 2, "high": 3}
STATES = ["no_evidence", "speculative", "emerging", "probable", "established", "foundational"]

DESIGN_FIX = {  # ref (lower) → (correct design, reason)
    "doi:10.53347/rid-217362": ("case_report", "Radiopaedia case of one male patient, not a review"),
    "doi:10.5772/intechopen.95837": ("narrative_review", "book chapter (narrative), not a systematic review"),
    "doi:10.1111/j.1758-8111.2012.00045.x": ("narrative_review", "narrative overview, not a systematic review"),
}
RCT_CAP = {  # ref (lower) → (max grade, reason)
    "doi:10.3390/nu15163654": ("moderate", "pilot trial, randomised allocation without blinding"),
    "doi:10.1016/j.cdnut.2025.104571": ("moderate", "secondary, exploratory analysis of a trial"),
}


def independent(c):
    return {(e.get("ref") or "").lower() for e in c.get("evidence", []) if not e.get("secondary_of")}


def main():
    data = json.load(open(CF))
    touched, n_ev, n_state, n_design = set(), 0, 0, 0
    for c in data["claims"]:
        notes = []
        for ev in c.get("evidence", []):
            ref = (ev.get("ref") or "").lower()
            if ref in DESIGN_FIX and ev.get("study_design") != DESIGN_FIX[ref][0]:
                d, why = DESIGN_FIX[ref]
                notes.append(f"{ev.get('ref')}: design {ev.get('study_design')}→{d} ({why})")
                n_design += 1
                if FIX:
                    ev["study_design"] = d
            g = ev.get("grade")
            if g not in RANK or ev.get("grade_upgrade"):
                continue
            new = loop.design_cap(g, DESIGN_FIX.get(ref, (ev.get("study_design"),))[0])
            why = f"design cap ({DESIGN_FIX.get(ref, (ev.get('study_design'),))[0]}), R-CLM-20"
            if ref in RCT_CAP and RANK[new] > RANK[RCT_CAP[ref][0]]:
                new, why = RCT_CAP[ref][0], RCT_CAP[ref][1] + ", R-CLM-20"
            if new != g:
                notes.append(f"{ev.get('ref')}: grade {g}→{new} ({why})")
                n_ev += 1
                if FIX:
                    ev["grade"] = new
                    ev.setdefault("_prov", {})["grade_source"] = "design_cap"
                    ev["_prov"]["grade_before_r_clm_20"] = g
        if c.get("status") not in ("superseded", "retired"):
            ec = c.get("evidence_confidence")
            pg = prop_grade(c.get("evidence", [])) if FIX else None
            if FIX:
                best = max((RANK[e["grade"]] for e in c.get("evidence", []) if e.get("grade") in RANK), default=None)
                tgt = pg or (next(k for k, v in RANK.items() if v == best) if best is not None else ec)
                if ec in RANK and tgt in RANK and RANK[tgt] < RANK[ec]:
                    notes.append(f"proposition grade {ec}→{tgt} (R-CLM-11 after recalibration)")
                    c["evidence_confidence"] = tgt
            ks = c.get("knowledge_state")
            if ks in STATES and STATES.index(ks) > STATES.index("emerging") and len(independent(c)) < 2:
                notes.append(f"knowledge_state {ks}→emerging (one independent study, R-CLM-21)")
                n_state += 1
                if FIX:
                    c["knowledge_state"] = "emerging"
        if notes:
            touched.add(c["id"])
            if not FIX:
                print(c["id"], *("\n    " + x for x in notes))
            else:
                c["updated"] = TODAY
                c.setdefault("history", []).append({"date": TODAY, "event": "grade recalibrated",
                                                    "detail": "; ".join(notes)})
    print(f"{'changed' if FIX else 'would change'}: {n_ev} evidence grade(s), {n_design} design label(s), "
          f"{n_state} knowledge state(s), across {len(touched)} claim(s)")
    if FIX and touched:
        json.dump(data, open(CF, "w"), ensure_ascii=False, indent=2)
        db.sync(verbose=False)
    qd = json.load(open(QF))
    qs = sorted({q["id"] for q in qd["questions"] for cl in q.get("claims", []) if cl["id"] in touched})
    print("recompile:", " ".join(qs))


if __name__ == "__main__":
    main()
