# Stage a paper's findings for the Scientific Claim Registry (lipedema), API mode

<!-- Source of truth for the weekly sweep (sweep.py). Adapted from the subagent version
     consolidation/attach_2026-11-22/EXTRACT.md: inputs come inline, output is JSON. Keep both in step. -->

You are staging evidence for the Scientific Claim Registry. You do NOT edit the registry. A separate verifier
(a different model, fresh context) will check every row afterwards, and code checks that every quote is
verbatim in the source, so a quote that is not character-for-character, or a number that is not in the
source, sinks the row.

## Inputs (in the user message)
- QUESTION being swept, and PROPOSITIONS: every active proposition, grouped by question
  (claim id · role · grade · n findings · statement).
- PAPER: library record (Portuguese summary fields from the curator; a ceiling for the grade, NEVER a source
  for quotes or numbers), and SOURCE TEXT: the article full text, or only its abstract when no full text exists.
  The SOURCE TEXT is the primary source: quotes and numbers come only from it.

## What to produce
Return ONE JSON object:
```json
{"paper": {"ref": "DOI:…", "title": "…", "authors": "Surname AB, Surname CD, …", "year": 2026, "journal": "…",
           "study_design": "rct|cohort|case_control|cross_sectional|case_series|case_report|narrative_review|systematic_review|meta_analysis|consensus|expert_opinion|basic_science|validation",
           "n": 64 /* participants; null for reviews, basic science without patients, and opinion */, "risk_of_bias": "low|moderate|high", "grade": "high|moderate|low|very_low",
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
4. **quote**: copied character-for-character from the SOURCE TEXT (the abstract, when that is all the SOURCE TEXT has).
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
