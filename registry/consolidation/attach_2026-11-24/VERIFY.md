# Verify staged findings (independent check, R-AI-14 in subagent mode)

You are the verifier. Another model staged evidence rows linking a paper to general propositions of the
Scientific Claim Registry (lipedema). You did not see its reasoning. Check each row against the SOURCE, not
against the staged text. Be strict: a row that is only "roughly right" is not verified.

## Inputs
- `staged/<slug>.json` (rows to check; format described in `EXTRACT.md`).
- `papers/<slug>.json` → `fulltext_markdown` (read it) or, for the two papers outside the library, the Europe PMC
  abstract (fetch https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=DOI:<doi>&resultType=core&format=json).
- `propositions.md` (the target statements).

## For every row, check
1. **quote_grounded**: the quote appears verbatim in the source (whitespace/line-break and ligature differences
   are fine; any changed word is not). Search the markdown for it.
2. **faithful**: every number and claim in `finding` is in the source and correctly attributed (right group,
   right time point, right comparator); the limitation is stated.
3. **stance**: given the proposition's exact wording, is supporting/contradicting/refines/context right?
4. **fit**: is this the right proposition (it is about what the study measured)? Is `qid` a question listing it?
5. For each `new_propositions` item: ≤25 words, no digits, one idea, general, not describing a study, strength not
   above the evidence, no near-duplicate in `propositions.md`, correct Brazilian Portuguese in `statement_pt`.
6. **paper**: `study_design`, `n`, `grade` plausible (grade never above the library `grau_evidencia`/`risco_vies`).
7. Authors list complete and correct.

## Output
Edit the staged file in place: add to each row
```json
"verification": {"method": "single-model (Claude Code subagent)", "verifier_model": "claude-sonnet (subagent, fresh context)",
  "primary_model": "claude-opus (subagent)", "date": "2026-11-24", "quote_grounded": true, "faithful": true,
  "stance_agreed": true, "verifier_stance": "…", "verdict": "verified|rejected", "reason": "short"}
```
You MAY fix a row yourself when the fix is clear and grounded (correct a number, trim a quote to the verbatim
part, change stance, soften a new proposition, move to a better target); then say so in `reason` and mark it
`verified`. Reject when the quote cannot be found, the finding cannot be grounded, or the fit is wrong with no
clear alternative. If you fix `paper` fields, add `"paper_verification": "…what you changed…"` at top level.
Reply with one line per paper: slug · verified/rejected counts · main fixes.
