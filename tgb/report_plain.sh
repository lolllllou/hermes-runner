#!/usr/bin/env bash
# Plain dry-run reports -> PRIVATE repo lolllllou/tajnox-engine, branch
# dryrun-reports-plain: runs/<run id>/ (overwritten each time) + latest/
# (incl. REPORT_FA.md). Content is scrubbed of secrets/phones by
# report_summary.py. Only one-line status/counts are printed (public log).
# usage: report_plain.sh STATE_DIR            -> loop every REPORT_EVERY s
#        ONCE=1 report_plain.sh STATE_DIR     -> single push (end of run)
set +e
STATE="$1"; EVERY="${REPORT_EVERY:-1200}"; BR=dryrun-reports-plain
URL="${PLAIN_URL:-https://x-access-token:${TAJNOX_REPO_TOKEN}@github.com/lolllllou/tajnox-engine.git}"
G(){ git -c user.name=dryrun -c user.email=dryrun@users.noreply.github.com "$@"; }
push_once(){
  W=$(mktemp -d); AT=$(date -u +%FT%TZ); O="$W/out"
  python3 "$GITHUB_WORKSPACE/tgb/report_summary.py" "$STATE" "$O" "$GITHUB_RUN_ID" "$AT" || { echo "plain report build failed"; rm -rf "$W"; return; }
  ok=no
  for i in 1 2 3 4; do
    # fresh clone of the newest branch tip each attempt (= pull --rebase; never force)
    R="$W/repo$i"
    if ! git clone -q --depth 1 -b "$BR" "$URL" "$R" >/dev/null 2>&1; then
      git ls-remote --exit-code "$URL" "refs/heads/$BR" >/dev/null 2>&1 && { sleep $((i * 5)); continue; }
      git init -q "$R" && git -C "$R" checkout -q -b "$BR"
    fi
    for d in "runs/$GITHUB_RUN_ID" latest; do rm -rf "$R/$d"; mkdir -p "$R/$d"; cp -r "$O"/. "$R/$d"/; done
    G -C "$R" add -A >/dev/null 2>&1
    G -C "$R" commit -qm "report $AT run $GITHUB_RUN_ID" >/dev/null 2>&1
    if G -C "$R" push -q "$URL" "HEAD:refs/heads/$BR" >/dev/null 2>&1; then ok=yes; break; fi
    sleep $((i * 5))
  done
  [ $ok = yes ] && echo "plain report pushed $(date -u +%T)" || echo "plain report push failed $(date -u +%T)"
  rm -rf "$W"
}
if [ -n "$ONCE" ]; then push_once; exit 0; fi
while true; do sleep "$EVERY"; push_once; done
