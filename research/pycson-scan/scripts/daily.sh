#!/usr/bin/env bash
# One full daily run: new snapshot folder -> collect (gap-fill retries) -> scan -> refresh top candidates -> rescan
# -> float map -> global solve -> copy results to $PYCSON_EXPORT_DIR (default ~/pycson_prices/export) -> after.sh (v0.7: buy list,
# ledger, float checklist, targets). Sequential.
# Start:  setsid nohup bash scripts/daily.sh > ~/pycson_prices/daily_$(date +%m%d).log 2>&1 < /dev/null &
set -u
cd "$(dirname "$0")/.." || exit 1      # repository root
P="$HOME/pycson_prices"; mkdir -p "$P"
n=1; while [ -e "$P/snap$n" ]; do n=$((n+1)); done
S="$P/snap$n"
echo "$(date) start snap$n"
for i in 1 2 3; do
  python3 -m pycson_scan.steamdt collect --out "$S"
  [ -f "$S/DONE.txt" ] && break
  [ -f "$S/STOPPED_auth.txt" ] && { echo "$(date) KEY REJECTED: save a valid key, then rerun"; exit 1; }
  echo "$(date) gaps left, retry $i"
done
[ -f "$S/DONE.txt" ] || { echo "$(date) collection incomplete"; exit 1; }
M="--buy buff163,youpin,c5game --sell buff163,youpin,c5game --knives"
python3 -m pycson_scan.cli --steamdt "$S" $M --out "$P/results_snap$n.csv" > "$P/summary_snap$n.json" || exit 1
python3 -m pycson_scan.solve --steamdt "$S" --workers "$(nproc)" --out "$P/solve_snap${n}_pre.csv" > "$P/solve_snap${n}_pre.json" || exit 1
python3 -m pycson_scan.steamdt refresh --results "$P/results_snap$n.csv,$P/results_snap${n}_knives.csv,$P/solve_snap${n}_pre.csv" --top 30 --out "${S}_refresh" || exit 1
python3 -m pycson_scan.cli --steamdt "$S,${S}_refresh" $M --out "$P/results_snap${n}b.csv" > "$P/summary_snap${n}b.json" || exit 1
python3 -m pycson_scan.lookup build --steamdt "$S,${S}_refresh" --map "$P/float_map.json" --csv "$P/float_map_snap$n.csv" || exit 1
python3 -m pycson_scan.solve --steamdt "$S,${S}_refresh" --out "$P/solve_snap$n.csv" > "$P/solve_snap$n.json" || exit 1
D="${PYCSON_EXPORT_DIR:-$P/export}"; mkdir -p "$D"
cp "$P/results_snap${n}b.csv" "$P/results_snap${n}b_knives.csv" "$P/summary_snap${n}b.json" "$P/float_map_snap$n.csv" "$P/solve_snap$n.csv" "$P/solve_snap$n.json" "$D/"
( cd "$P" && python3 -m zipfile -c "$D/pycson_snap${n}_data.zip" "snap$n" "snap${n}_refresh" )
bash scripts/after.sh "$n" || echo "$(date) after.sh failed (the snapshot itself is complete)"
echo "$(date) ALL DONE snap$n -> $D"
