# Repair evidence quotes (R-AI-13): the quote must come from the ARTICLE, not from the library summary

The Scientific Claim Registry (lipedema) stores, for each piece of evidence, a `quote`: a verbatim span of the
source that grounds the finding. For the rows in your batch the quote is NOT in the article: it came from an older version of the curator's
Portuguese summary (the library "ficha"), or from a corrupted text extraction (lost ± or decimal signs, e.g.
"0.140.03"). Replace it with a span of the article.

## Input: `batchNN.json`
A list of papers: `ref` (DOI), `title`, `markdown` (full text of the article, READ IT; null for a few papers),
`ficha` (library card, only for orientation), and `rows`: each row is one evidence entry,
`{claim, i, statement (the general proposition), stance, finding (the study's result as recorded), old_quote}`.
Read the `markdown`; when the markdown shows broken symbols (control characters, "< 05"), also read the PDF with
`pdftotext <pdf> -` and quote from whichever is clean (the checker accepts markdown, PDF or abstract). When both are
null, the source is the Europe PMC abstract:
`https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=DOI:%22<doi>%22&resultType=core&format=json`
(for a `PMID:` ref use `query=EXT_ID:<pmid>%20AND%20SRC:MED`).

## For every row
1. Find, in the article, the sentence(s) that ground the `finding` as it relates to the `statement`. Prefer the
   Results or the Abstract; a table row may be quoted as it appears. Copy it **character for character**:
   no ellipses joining distant sentences, no paraphrase, no translation. Keep it under ~400 characters (a full
   sentence may be longer if needed). The same paper may need different quotes for different rows.
2. `quote_location`: e.g. "Abstract, Results", "Results, Table 2", "Discussion".
3. Check the recorded `finding` against the article. `finding_ok: true` when every number and claim in it is in the
   article and correctly attributed. Otherwise `finding_ok: false` and give a corrected `finding` in English
   (one or two sentences: design, n, population, comparator, result with numbers only if they are in the article,
   main limitation). Do not change the proposition and do not change the stance.
4. If the row does not bear on the proposition at all (wrong paper, wrong population, the finding belongs to another
   study the paper cites), say so in `reason` starting with `NOT RELEVANT:`; it will be reviewed.
5. If the article truly contains nothing that grounds the finding, still return the row with `quote: ""` and
   explain in `reason` (it will be reviewed by hand).

## Output: `batchNN.out.json` (same folder), one object per row
```json
[{"ref": "DOI:…", "claim": "SCR-LIP-…", "i": 3, "quote": "…", "quote_location": "…",
  "finding_ok": true, "finding": "only when finding_ok is false", "reason": "short"}]
```
Then run `python3 fix_quotes.py check` from this folder. It verifies every quote is verbatim against the source
(other batches may still be missing; ignore those). Fix any of YOUR rows it flags until they pass. Write no other
file and do not touch claims.json. Reply with: rows done · findings corrected · rows with empty quote.
