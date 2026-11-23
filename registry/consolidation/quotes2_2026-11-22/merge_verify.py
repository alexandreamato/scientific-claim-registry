#!/usr/bin/env python3
"""Fold the independent verifier's verdicts (verify_*.out.json) into batchNN.out.json before `fix_quotes.py apply`.
fix → corrected finding (and stance, if given); rejected → the row is listed for removal into `removed_evidence`
(printed as a REMOVE_ROWS block to paste into fix_quotes.py, so the decision stays visible in code)."""
import json, glob, os
HERE = os.path.dirname(os.path.abspath(__file__))
V = {}
for f in glob.glob(os.path.join(HERE, "verify_*.out.json")):
    for r in json.load(open(f)):
        V[(r["claim"], int(r["i"]))] = r
counts, rej = {"verified": 0, "fix": 0, "rejected": 0}, {}
for f in sorted(glob.glob(os.path.join(HERE, "batch[0-9][0-9].out.json"))):
    rows = json.load(open(f))
    for r in rows:
        x = V.get((r["claim"], int(r["i"])))
        if not x:
            continue
        counts[x["verdict"]] = counts.get(x["verdict"], 0) + 1
        if x["verdict"] == "fix":
            if x.get("finding"):
                r["finding"] = x["finding"]; r["finding_ok"] = False
            if x.get("stance"):
                r["stance"] = x["stance"]; r["stance_reason"] = x.get("reason", "")[:200]
            r["reason"] = (r.get("reason", "") + " | verifier fix: " + x.get("reason", ""))[:800]
        elif x["verdict"] == "rejected":
            rej[(r["claim"], r["ref"].lower())] = x.get("reason", "")[:200]
    json.dump(rows, open(f, "w"), ensure_ascii=False, indent=1)
print(counts)
print("REMOVE_ROWS = {")
for k, v in sorted(rej.items()):
    print(f"    {k!r}: {v!r},")
print("}")
