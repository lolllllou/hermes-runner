#!/usr/bin/env bash
# Every REPORT_EVERY seconds: encrypt dry-run state with the owner's RSA public key
# and force-push it to a private branch. Nothing readable ever reaches public logs.
set +e
STATE="$1"; EVERY="${REPORT_EVERY:-1200}"
while true; do
  sleep "$EVERY"
  W=$(mktemp -d)
  K=$(openssl rand -hex 32)
  tail -c 3000000 "$STATE/run.log" > "$W/run.log" 2>/dev/null
  cp "$STATE"/*.jsonl "$STATE"/*.db "$W"/ 2>/dev/null
  date -u +%FT%TZ > "$W/at.txt"; echo "$GITHUB_RUN_ID" >> "$W/at.txt"
  tar cz -C "$W" . | openssl enc -aes-256-cbc -pbkdf2 -salt -pass "pass:$K" -out "$W/r.bin"
  printf '%s' "$K" | openssl pkeyutl -encrypt -pubin -inkey "$GITHUB_WORKSPACE/tgb/study_pub.pem" -out "$W/r.key"
  R="$W/repo"; git init -q "$R"; cp "$W/r.bin" "$W/r.key" "$R"/
  git -C "$R" -c user.name=dryrun -c user.email=dryrun@users.noreply.github.com add -A >/dev/null
  git -C "$R" -c user.name=dryrun -c user.email=dryrun@users.noreply.github.com commit -qm "report $(date -u +%FT%TZ)" >/dev/null
  git -C "$R" push -qf "https://x-access-token:${TAJNOX_REPO_TOKEN}@github.com/lolllllou/tajnox-engine.git" HEAD:refs/heads/dryrun-reports >/dev/null 2>&1 && echo "report pushed $(date -u +%T)" || echo "report push failed $(date -u +%T)"
  rm -rf "$W"
done
