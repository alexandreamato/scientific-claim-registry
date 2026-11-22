# Attach a paper's findings to general propositions (R-CLM-19), staging file only

You are staging evidence for the Scientific Claim Registry (lipedema). You do NOT edit the registry. For each paper
you are given, write one staged JSON file. A separate verifier with a fresh context will check every row afterwards,
so a quote that is not verbatim, or a number that is not in the source, sinks the row.

## Inputs
- `papers/<slug>.json`: library record (Portuguese summary fields from the curator), plus `fulltext_markdown`
  (the full text: READ IT, it is the primary source) and `pdf`. Two papers are not in the library: their `note`
  tells you to use the Europe PMC abstract (fetch it; it is the only source text then).
- `propositions.md`: every active proposition, grouped by question (claim id · role · grade · n findings · statement).
- Papers with `supersedes` were wrongly written on 2026-11-22 as a long single-paper claim (`old_claim`). Your job
  for them is the same as for a new paper; the old claim will be marked superseded by whatever you attach.

## What to produce
`staged/<slug>.json`:
```json
{"paper": {"ref": "DOI:…", "title": "…", "authors": "Surname AB, Surname CD, …", "year": 2026, "journal": "…",
           "study_design": "rct|cohort|case_control|cross_sectional|case_series|case_report|review|systematic_review|meta_analysis|consensus|expert_opinion|basic_science|validation",
           "n": 64, "risk_of_bias": "low|moderate|high", "grade": "high|moderate|low|very_low",
           "supersedes": "SCR-LIP-…"  /* only if the input has it */},
 "new_propositions": [{"key": "NEW1", "qid": "SQ-LIP-…", "role": "supporting|refines|context|contradicting",
                       "statement": "…", "statement_pt": "…", "claim_type": "clinical_association|therapeutic|diagnostic|epidemiologic|definitional|causal"}],
 "rows": [{"target": "SCR-LIP-…" or "NEW1", "qid": "SQ-LIP-…", "stance": "supporting|contradicting|refines|context",
           "quote": "verbatim sentence(s) from the source", "quote_location": "Abstract / Results, Table 2 …",
           "finding": "…", "note": "optional caveat"}],
 "skip_reason": "only if nothing should be attached"}
```

## Rules
1. **Target existing propositions first.** Read the whole `propositions.md`; a finding belongs where a proposition
   says the general thing the study measured (e.g. a shock-wave RCT → the proposition about shock-wave/ESWT or about
   conservative physical therapies). One paper can feed several propositions, in several questions; usually 1-3 rows.
   `qid` must be a question that actually links that proposition (see the heading it is under).
2. **New proposition only when nothing fits**: ≤25 words, one idea, NO digits at all (no n, %, p, numbered stage,
   "type III"), does not describe a study ("One trial reported…"), strength matching the evidence ("may be
   associated with", "is reported to"). It must be general enough that other papers could support or contradict it.
   Give `statement_pt` in Brazilian Portuguese. Check first that no twin exists in another question.
3. **stance** relative to the proposition: supporting / contradicting / refines (narrows, qualifies, sub-group) /
   context (relevant background, does not test it). A null result on an efficacy proposition is contradicting.
4. **quote**: copied character-for-character from the full text (or abstract for the two non-library papers).
   No ellipses joining distant sentences, no paraphrase. Table rows may be quoted as they appear.
5. **finding**: one or two sentences in English with the specific result: design, n, population, comparator,
   effect size with CI/p when given, follow-up, and the main limitation ("uncontrolled", "cross-sectional",
   "single case"). Every number must appear in the source.
6. **grade (GRADE certainty of this paper's evidence)**: start from design (RCT high, observational low, case
   series/report and opinion very_low; narrative review very_low; consensus low) and downgrade for risk of bias,
   tiny n, industry conflict, indirectness. The library `grau_evidencia` (N1-N6/PC) and `risco_vies` are a ceiling:
   never grade above them. Code will cap again.
7. **Narrative reviews / editorials** that only restate other studies: attach only if they add something of their
   own (an explicit position, a framework); otherwise give `skip_reason`. Never attach a review's citation of another
   study as if it were this paper's finding.
8. **Be neutral.** Record what the paper found, including results that contradict widely held positions.
9. A protocol or guideline paper (e.g. ultrasound protocol) is `consensus` or `expert_opinion`; attach as
   context/supporting to diagnostic propositions only for what it actually proposes.
10. Do not write any file other than your `staged/<slug>.json` files. Reply with one line per paper:
    slug · rows · new propositions · or skip reason.
