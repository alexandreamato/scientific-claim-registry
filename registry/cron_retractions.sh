#!/bin/bash
# Weekly hygiene (launchd): (1) retraction scan + auto-ban; (2) rotating CONTRADICTION SWEEP (R-AI-12) —
# the loop always runs a contradiction-seeking retrieval pass (Europe PMC null/negative), here applied to
# 2 rotating questions/week so the evidence base keeps hunting disconfirming evidence automatically;
# (3) rebuild + deploy + purge ONLY if anything changed; (4) quality audit (report); (5) commit the
# week's evidence change to the public repo, so the history shows WHICH evidence moved. See the .plist.
# Uses system tools (python3 stdlib, rsync, curl, ssh) + the OpenRouter key (~/.config). bib is optional.
export PATH="/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin"
set -u
# Resolve o diretório raiz do projeto dinamicamente (Fase 1/2 de Descentralização)
BIO="$(cd "$(dirname "$0")/.."; pwd)"
LOG="$BIO/registry/retractions.log"
ZONE="d3acb1b294cdbd9c19e801ab83b495a5"
DEST="alexandre@91.98.19.157:/home/alexandre/web/scientificclaims.org/public_html/"

cd "$BIO/registry" || exit 1
echo "===== $(date '+%Y-%m-%d %H:%M') weekly hygiene =====" >> "$LOG"
BEFORE="$(md5 -q claims.json 2>/dev/null)$(md5 -q questions.json 2>/dev/null)"
# Corpus size before the run, so step (5) can state what this week actually added.
COUNTS_BEFORE="$(python3 -c "import json;c=json.load(open('claims.json'));cl=c['claims'] if isinstance(c,dict) else c;print(len(cl),sum(len(x.get('evidence',[])) for x in cl))" 2>/dev/null || echo '? ?')"

# (1) Retraction hygiene (R-CLM-10)
python3 curate.py check-retractions --ban >> "$LOG" 2>&1

# (1b) Evidence-title self-heal (R-CLM-16): backfill any DOI/PMID evidence missing a title, so the
# 'Evidence over time' hover / refs never regress to a bare DOI. Idempotent; then assert the guard.
python3 enrich_evidence.py >> "$LOG" 2>&1
if ! python3 enrich_evidence.py --check >> "$LOG" 2>&1; then
  echo "  ⚠ TITLE GUARD: DOI/PMID evidence without a title remains (see above) — R-CLM-16." >> "$LOG"
fi

# (2) Rotating contradiction sweep (R-AI-12): 2 questions/week, cycling through all.
#
# PREFLIGHT. From 2026-09-27 to 2026-11-15 the LLM key was missing on the machine running this job:
# loop.py exited with "No LLM key" every week, the rotation pointer advanced anyway, and the log said
# "contradiction sweep: SQ-…" as if it had run — 18 questions were "swept" with nothing done. Now the
# pointer only advances for questions whose loop actually exited 0, and a missing key is a loud ⚠.
#
# bib serve (semantic retrieval over ~/lipedema) is started for the run if it is not up, and stopped
# afterwards; without it the library side falls back to the FTS5 index (registry/library.db).
BIB_HOME="${BIB_DIR:-$HOME/lipedema}"
BIB_PID=""
if ! curl -s -m 3 http://127.0.0.1:8900/health | grep -q '"ok"'; then
  if [ -x "$BIB_HOME/bib" ]; then
    (cd "$BIB_HOME" && ./bib serve >/dev/null 2>&1) & BIB_PID=$!
    for _ in $(seq 1 30); do
      curl -s -m 2 http://127.0.0.1:8900/health | grep -q '"ok"' && break; sleep 1
    done
  fi
fi
if curl -s -m 3 http://127.0.0.1:8900/health | grep -q '"ok"'; then
  echo "  bib serve: up${BIB_PID:+ (started for this run, pid $BIB_PID)}" >> "$LOG"
else
  echo "  ⚠ bib serve: DOWN — library retrieval will use the stale FTS5 fallback." >> "$LOG"
fi
QIDS=( $(python3 -c "import json;print(' '.join(sorted(q['id'] for q in json.load(open('questions.json'))['questions'])))") )
N=${#QIDS[@]}
PTR=$(cat .contra_rotation 2>/dev/null || echo 0)
SWEPT=""
# Since 2026-11-23 the sweep is sweep.py, not loop.py (paused 22/11: loop.py wrote pre-R-CLM-19 single-paper
# claims and grounded quotes against the ficha). sweep.py stages each paper's findings against the existing
# propositions with one model, checks every quote verbatim in the ARTICLE in code, has a second model verify,
# attaches only verified rows (attach_findings.py) and recompiles the touched questions with checks.
# SCR_SWEEP=0 pauses it again without editing this file.
if [ "${SCR_SWEEP:-1}" != "1" ]; then
  echo "  ⚠ contradiction sweep PAUSED (SCR_SWEEP=0); rotation kept at $PTR (${QIDS[$PTR]})." >> "$LOG"
elif ! python3 -c "import sys, ingest; sys.exit(0 if ingest.provider() else 1)" 2>/dev/null; then
  echo "  ⚠ NO LLM KEY on $(scutil --get ComputerName 2>/dev/null || hostname): sweep SKIPPED, rotation kept at $PTR (${QIDS[$PTR]}). Restore ~/.config/scr_openrouter_token." >> "$LOG"
else
  DONE=0
  for i in 0 1; do
    idx=$(( (PTR + i) % N )); qid="${QIDS[$idx]}"
    if python3 sweep.py "$qid" --accept 4 --commit >> "$LOG" 2>&1; then
      SWEPT="$SWEPT $qid"; DONE=$(( DONE + 1 ))
    else
      echo "  ⚠ sweep.py FAILED on $qid — rotation stops here, it is retried next week." >> "$LOG"
      break
    fi
  done
  echo $(( (PTR + DONE) % N )) > .contra_rotation
  echo "  contradiction sweep:${SWEPT:- (none completed)}" >> "$LOG"
fi
# bib serve stays up until after the quality audit (4), which needs the curated grades; see below.

# (2b) Language-leak guard (R-SITE-16): the sweep recompiles answers, which can drift to the wrong
# language (a bottom_line_pt in Spanish, a change_pt in English). Flag it before it ships.
if ! python3 lang_check.py >> "$LOG" 2>&1; then
  echo "  ⚠ LANG GUARD: field(s) in the wrong language (see above) — R-SITE-16." >> "$LOG"
fi

# (3) Rebuild + deploy ONLY if the retraction scan or the sweep changed the registry.
AFTER="$(md5 -q claims.json 2>/dev/null)$(md5 -q questions.json 2>/dev/null)"
if [ "$BEFORE" != "$AFTER" ]; then
  echo "  changes → rebuild + deploy" >> "$LOG"
  cd "$BIO/site" || exit 1
  python3 build_questions.py >> "$LOG" 2>&1
  python3 build_site.py >> "$LOG" 2>&1
  python3 build_home.py >> "$LOG" 2>&1
  # launchd's PATH finds /usr/bin/rsync first, which on macOS is openrsync and rejects --chmod
  # ("invalid argument"): on 2026-11-22 the upload failed while the log still said "deployed".
  RSYNC=/opt/homebrew/bin/rsync; [ -x "$RSYNC" ] || RSYNC=rsync
  DEPLOY_OK=1
  "$RSYNC" -az --delete --chmod=D755,F644 --exclude='.inbox' --exclude='*.py' --exclude='deploy.md' --exclude='CLAUDE.md' \
        --exclude='.git' --exclude='.claude' -e "ssh -p 22 -o StrictHostKeyChecking=accept-new" \
        ./ "$DEST" >> "$LOG" 2>&1 || DEPLOY_OK=0
  CF="${SCR_CF_TOKEN:-$( [ -f "$HOME/.config/scr_cf_token" ] && cat "$HOME/.config/scr_cf_token" )}"
  # Fallback: the author's purge-only token (~/.config/cloudflare/purge.env), which also covers this zone.
  if [ -z "$CF" ] && [ -f "$HOME/.config/cloudflare/purge.env" ]; then
    CF="$(set -a; . "$HOME/.config/cloudflare/purge.env"; echo "${CF_PURGE_TOKEN:-}")"
  fi
  [ -z "$CF" ] && echo "  ⚠ no Cloudflare purge token — cache NOT purged." >> "$LOG"
  if [ -n "$CF" ]; then
    curl -s -X POST -H "Authorization: Bearer $CF" \
      -H "Content-Type: application/json" \
      "https://api.cloudflare.com/client/v4/zones/$ZONE/purge_cache" \
      --data '{"purge_everything":true}' >> "$LOG" 2>&1
  fi
  if [ "$DEPLOY_OK" = 1 ]; then echo "  deployed." >> "$LOG"
  else echo "  ⚠ DEPLOY FAILED: rsync error above — the site was NOT updated." >> "$LOG"; fi
else
  echo "  no changes; nothing to deploy." >> "$LOG"
fi

# (4) Quality audit (R-CLM-13 safety net) — report-only. It needs the bib API: without it audit_quality.py falls back
# to a heuristic and reported "clean" every week while 46 N6 papers sat above their curated ceiling (found 2026-11-22).
if ! curl -s -m 5 http://127.0.0.1:8900/health | grep -q ok; then
  echo "  ⚠ QUALITY AUDIT SKIPPED: bib API down, the curated-ceiling check cannot run." >> "$LOG"
fi
cd "$BIO/registry" || exit 1
OVER=$(python3 audit_quality.py 2>/dev/null | sed -n 's/^=== OVER-GRADED.*(\([0-9]*\)).*/\1/p')
if [ -n "$OVER" ] && [ "$OVER" -gt 0 ]; then
  echo "  ⚠ QUALITY AUDIT: $OVER over-graded evidence item(s) vs curated bib grau — run audit_quality.py --fix + recompile." >> "$LOG"
else
  echo "  quality audit: clean (no over-grading)." >> "$LOG"
fi
# R-AI-13: no evidence quote may be the curator's ficha text instead of the article (128 were, until 2026-11-22).
QA=$(python3 audit_quotes.py 2>/dev/null | tail -1)
case "$QA" in *": 0 quote"*) echo "  quote audit: clean." >> "$LOG" ;; *) echo "  ⚠ $QA — see audit_quotes.py." >> "$LOG" ;; esac
# R-AI-13, the stronger check (2026-11-23): every active quote must be verbatim in the ARTICLE (markdown, PDF or
# Europe PMC abstract). audit_quotes.py only sees quotes still present in the CURRENT ficha; 60 quotes from older
# fichas or corrupted extractions slipped past it.
QV=$(python3 check_quotes_all.py 2>/dev/null | grep '^failing:')
case "$QV" in "failing: 0 "*) echo "  quote recheck (article text): clean." >> "$LOG" ;; *) echo "  ⚠ quote recheck: ${QV:-did not run} — see consolidation/quote_recheck_*.json." >> "$LOG" ;; esac
# R-CLM-20/21: design caps (GRADE start) and the one-study state cap. Report only; fixing needs a recompile.
DESIGN=$(python3 fix_grades.py 2>/dev/null | tail -2 | head -1)
case "$DESIGN" in
  *"would change: 0 evidence grade(s), 0 design label(s), 0 knowledge state(s)"*) echo "  design/state caps: clean." >> "$LOG" ;;
  *) echo "  ⚠ DESIGN CAP (R-CLM-20/21): $DESIGN — run fix_grades.py --fix + recompile_agent.py prep --since regrade." >> "$LOG" ;;
esac

[ -n "$BIB_PID" ] && { pkill -P "$BIB_PID" 2>/dev/null; kill "$BIB_PID" 2>/dev/null; }

# (5) Public provenance: record the week in the public repo, so the git history shows WHICH evidence
# moved — the project's own thesis (versioned memory) demonstrated in the repository, not just
# described in it.
#
# This commit is PATHSPEC-SCOPED and never touches the author's staging area. Both matter, because
# this runs unattended against a PUBLIC repo: `git commit` without a pathspec commits the WHOLE index,
# so anything left staged from an interrupted session would be published on Sunday at 04:30. With the
# pathspec, git builds a temporary index from HEAD + these two paths only; whatever else the author had
# staged stays staged and unpublished. The emptiness check is scoped the same way and compares the
# WORKING TREE against HEAD, so no `git add` is needed at all — the author's index is left untouched.
#
# Never fatal and never interactive — the deploy already succeeded above, so a network or credential
# failure may only become a log line. GIT_TERMINAL_PROMPT=0 makes git RETURN an error instead of
# blocking the cron forever on a password prompt (macOS ships no `timeout`), and the low-speed limits
# abort a transfer stalled under 1 KB/s for 30 s. NOTE: the push carries the whole branch, so any
# commit the author left unpushed on `main` goes out with it — that is git, not a leak, but it means
# `main` should not be used to park work that is not meant to be public.
if [ "$BEFORE" != "$AFTER" ] && [ -d "$BIO/.git" ]; then
  cd "$BIO" || exit 1
  COUNTS_AFTER="$(python3 -c "import json;c=json.load(open('registry/claims.json'));cl=c['claims'] if isinstance(c,dict) else c;print(len(cl),sum(len(x.get('evidence',[])) for x in cl))" 2>/dev/null || echo '? ?')"
  read -r CB EB <<< "$COUNTS_BEFORE"; read -r CA EA <<< "$COUNTS_AFTER"
  DELTA="claims $CB -> $CA, evidence $EB -> $EA"
  export GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=/usr/bin/true
  export GIT_HTTP_LOW_SPEED_LIMIT=1000 GIT_HTTP_LOW_SPEED_TIME=30
  SEEDS="registry/claims.json registry/questions.json"
  if git diff --quiet HEAD -- $SEEDS 2>/dev/null; then
    echo "  git: nothing to commit (seeds unchanged)." >> "$LOG"
  else
    git commit -q \
      -m "Weekly sweep $(date '+%Y-%m-%d'):$SWEPT" \
      -m "Layer 1 surveillance: rotating contradiction sweep (R-AI-12) over the questions above; new evidence verified on ingest (R-AI-13/14). Corpus: $DELTA." \
      -m "Automated by registry/cron_retractions.sh" \
      -- $SEEDS >> "$LOG" 2>&1
    if git push -q origin main >> "$LOG" 2>&1; then
      echo "  git: committed + pushed ($DELTA)." >> "$LOG"
    else
      echo "  ⚠ git: commit ok, PUSH FAILED — it will go out next run (or run: git -C \"$BIO\" push origin main)." >> "$LOG"
    fi
  fi
fi
