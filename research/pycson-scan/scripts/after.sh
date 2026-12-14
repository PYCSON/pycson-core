#!/usr/bin/env bash
# v0.7: everything that follows a finished snapshot. No network, no API quota -> safe to run at any time, also
# while a collection is running. Takes about a minute.
#   bash scripts/after.sh            # the newest finished snapshot
#   bash scripts/after.sh 4          # snapshot number 4
#   FILTERS=~/my_filters.json bash scripts/after.sh     # with your own limits
# Writes into ~/pycson_prices and copies to $PYCSON_EXPORT_DIR (default ~/pycson_prices/export):
#   solve_snapN.csv      best contracts (blind, depth-aware), ranked by score
#   buylist_snapN.csv    the same contracts unit by unit: what to buy, where, up to which price
#   checklist_snapN.csv  the by-hand float test: 30 items, the float limit to filter by, the break-even price
#   targets_snapN.csv    items worth pulling individual listings for (input of pycson_scan.listings)
#   ledger_report.json / ledger_families.csv   predictions written down earlier vs. today's prices
set -u
cd "$(dirname "$0")/.." || exit 1      # repository root
P="$HOME/pycson_prices"
n="${1:-}"
if [ -z "$n" ]; then n=0; for d in "$P"/snap*/DONE.txt; do [ -f "$d" ] || continue; k=$(basename "$(dirname "$d")"); k=${k#snap}; case "$k" in *[!0-9]*) continue;; esac; [ "$k" -gt "$n" ] && n=$k; done; fi
S="$P/snap$n"
[ -f "$S/DONE.txt" ] || { echo "没有找到采完的快照（$S/DONE.txt 不存在）"; exit 1; }
SRC="$S"; [ -d "${S}_refresh/batches" ] && SRC="$S,${S}_refresh"
W=$(nproc 2>/dev/null || echo 4)
F=""; [ -n "${FILTERS:-}" ] && F="--filters $FILTERS"
echo "$(date) after.sh snap$n ($SRC), workers $W"
python3 -m pycson_scan.solve --steamdt "$SRC" --out "$P/solve_snap$n.csv" --json "$P/solve_snap$n.contracts.json" \
  --buylist "$P/buylist_snap$n.csv" --workers "$W" $F > "$P/solve_snap$n.json" || exit 1
python3 -m pycson_scan.ledger mark --steamdt "$SRC" > "$P/ledger_mark_snap$n.json" || exit 1
python3 -m pycson_scan.ledger record --json "$P/solve_snap$n.contracts.json" --note "snap$n" > "$P/ledger_record_snap$n.json" || exit 1
python3 -m pycson_scan.ledger report --out "$P/ledger_families.csv" > "$P/ledger_report.json" || exit 1
python3 -m pycson_scan.targets --steamdt "$SRC" --out "$P/targets_snap$n.csv" --checklist "$P/checklist_snap$n.csv" > "$P/targets_snap$n.json" || exit 1
cp "$P/targets_snap$n.csv" "$P/targets.csv"
D="${PYCSON_EXPORT_DIR:-$P/export}"
if mkdir -p "$D" 2>/dev/null; then
  cp "$P/solve_snap$n.csv" "$P/solve_snap$n.json" "$P/buylist_snap$n.csv" "$P/checklist_snap$n.csv" "$P/targets_snap$n.csv" \
     "$P/ledger_report.json" "$P/ledger_families.csv" "$D/" 2>/dev/null
fi
cat "$P/solve_snap$n.json"; echo; cat "$P/ledger_record_snap$n.json" "$P/ledger_mark_snap$n.json"
echo "$(date) AFTER DONE snap$n -> $D"
