#!/usr/bin/env bash
# Every SNAP_EVERY seconds: consistent copy of the dry-run state (SQLite via the
# backup API, other files copied), tar + AES encrypt with $PASS, atomic replace
# of $OUT. Stops cleanly when /tmp/snap.stop exists. Prints no content.
set +e
EVERY="${SNAP_EVERY:-60}"; n=0
while true; do
  for _ in $(seq 1 $((EVERY / 5))); do [ -f /tmp/snap.stop ] && exit 0; sleep 5; done
  W=$(mktemp -d)
  python3 - "$STATE" "$W" <<'PY'
import glob, os, shutil, sqlite3, sys
src, dst = sys.argv[1], sys.argv[2]
for f in glob.glob(os.path.join(src, "*")):
    b = os.path.basename(f)
    if not os.path.isfile(f) or b.endswith(("-wal", "-shm", "-journal")):
        continue
    if b.endswith(".db"):
        s = sqlite3.connect(f); d = sqlite3.connect(os.path.join(dst, b))
        s.backup(d); d.close(); s.close()
    elif b == "run.log":
        with open(f, "rb") as fh:
            fh.seek(max(os.path.getsize(f) - 2000000, 0))
            open(os.path.join(dst, b), "wb").write(fh.read())
    else:
        shutil.copy2(f, dst)
PY
  if [ $? -eq 0 ] && [ ! -f /tmp/snap.stop ]; then
    tar cz -C "$W" . | openssl enc -aes-256-cbc -pbkdf2 -salt -pass "pass:$PASS" -out "$OUT.tmp" \
      && [ ! -f /tmp/snap.stop ] && mv -f "$OUT.tmp" "$OUT" && n=$((n + 1))
    [ $((n % 30)) -eq 1 ] && echo "state snapshot $n at $(date -u +%T)"
  fi
  rm -rf "$W" "$OUT.tmp"
done
