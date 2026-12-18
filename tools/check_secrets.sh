#!/usr/bin/env bash
# Run before every push:  bash tools/check_secrets.sh
# Fails if anything that looks like a secret or private data is tracked by git (or would be added).
cd "$(dirname "$0")/.." || exit 1
fail=0
files=$(git ls-files --cached --others --exclude-standard 2>/dev/null || find . -type f -not -path './.git/*')

for f in $files; do
  case "$f" in
    .env|*/.env) echo "BLOCK: $f must never be committed"; fail=1 ;;
    data/*.db|data/profile.md) echo "BLOCK: $f is personal data"; fail=1 ;;
  esac
done

# key / private-link patterns (the example file and this script are allowed to mention them)
hits=$(echo "$files" | grep -v -e '^tools/check_secrets.sh$' -e '^\.env\.example$' -e '\.json$' | xargs -r grep -nIE \
  'sk-ant-[A-Za-z0-9_-]{10,}|sk-[A-Za-z0-9]{20,}|calendar\.google\.com/calendar/ical/[^ ]*private|AKIA[0-9A-Z]{16}' 2>/dev/null)
if [ -n "$hits" ]; then echo "BLOCK: possible secret:"; echo "$hits"; fail=1; fi

if [ $fail -eq 0 ]; then echo "OK: no secrets or personal data found."; fi
exit $fail
