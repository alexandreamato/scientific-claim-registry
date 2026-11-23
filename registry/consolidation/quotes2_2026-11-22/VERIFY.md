# Verify corrected findings (independent check, R-AI-14 in subagent mode)

Another model rewrote some evidence `finding`s of the Scientific Claim Registry (lipedema) after reading the
articles. You did not see its reasoning. Check each rewritten finding against the SOURCE.

Inputs, in this folder: `batchNN.json` (papers: `ref`, `markdown` full-text path or null, rows with the general
proposition `statement`) and `batchNN.out.json` (the new rows). Check rows with `"finding_ok": false`, AND rows whose `reason` raises a doubt about the stance or relevance (e.g. "stance may be wrong", "context", "NOT RELEVANT", "weak").
Source: the `markdown` file; if null, the PDF `~/lipedema/pdfs/<doi with non-alphanumerics replaced by _>.pdf`
(read with `pdftotext file -`), else the Europe PMC abstract
(`https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=DOI:%22<doi>%22&resultType=core&format=json`).

For each row decide:
1. **faithful**: every number and claim in the new `finding` is in the source and correctly attributed (right group,
   time point, comparator); nothing added from another paper.
2. **fits**: the finding is relevant to the proposition `statement` with the row's stance (the stance is the one in
   batchN.json unless the out row has its own `stance`).

3. **stance**: is supporting/contradicting/refines/context right for the proposition's exact wording? A null
   result on the proposition is contradicting; background that does not test it is context.

Write `verify.out.json`: `[{"ref", "claim", "i", "verdict": "verified|fix|rejected", "finding": "<corrected text,
only for fix>", "stance": "<only if it must change>", "reason": "short"}]`. Use `fix` when a small, grounded change makes it right (give the full corrected
finding). Use `rejected` when the finding cannot be grounded or the row does not bear on the proposition at all.
Write no other file. Reply with counts per verdict and one line per non-verified row.
