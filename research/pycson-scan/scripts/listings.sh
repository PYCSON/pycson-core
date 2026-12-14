#!/usr/bin/env bash
# v0.7.1: one run with REAL individual listings (C5GAME open platform). Needs your app-key in ~/.c5_key.
# It only reads listings. It never buys.
#   start:     setsid nohup bash scripts/listings.sh > ~/pycson_prices/listings_run.log 2>&1 < /dev/null &
#   progress:  bash scripts/listings.sh progress
# Steps: 1) probe one item (stops here if the key or the reply format is wrong)  2) fetch up to LIMIT cheapest
# listings of every target item (resumable: start it again after any stop)  3) global solve with those listings
# 4) fodder table (what qualifying floats really cost)  5) copy results to $PYCSON_EXPORT_DIR (default ~/pycson_prices/export).
# Optional: LIMIT=400 (listings per item)  PAUSE=1.0 (seconds between requests)  SNAP=4 (snapshot number)
set -u
cd "$(dirname "$0")/.." || exit 1      # repository root
P="$HOME/pycson_prices"; L="$P/listings_c5"; LIMIT="${LIMIT:-400}"; PAUSE="${PAUSE:-1.0}"
if [ "${1:-}" = progress ]; then
  python3 -m pycson_scan.listings progress --out "$L"
  pgrep -af "pycson_scan\.listings collect" || echo "（采集进程不在运行）"
  tail -3 "$P/listings_run.log" 2>/dev/null; tail -2 "$L/errors.log" 2>/dev/null
  exit 0
fi
n="${SNAP:-}"
if [ -z "$n" ]; then n=0; for d in "$P"/snap*/DONE.txt; do [ -f "$d" ] || continue; k=$(basename "$(dirname "$d")"); k=${k#snap}; case "$k" in *[!0-9]*) continue;; esac; [ "$k" -gt "$n" ] && n=$k; done; fi
S="$P/snap$n"; [ -f "$S/DONE.txt" ] || { echo "没有找到采完的快照"; exit 1; }
SRC="$S"; [ -d "${S}_refresh/batches" ] && SRC="$S,${S}_refresh"
[ -s "$HOME/.c5_key" ] || { echo "没有找到 ~/.c5_key（先把 C5 的 app-key 存进去）"; exit 1; }
T="$P/targets_snap$n.csv"
[ -f "$T" ] || python3 -m pycson_scan.targets --steamdt "$SRC" --out "$T" --checklist "$P/checklist_snap$n.csv" > "$P/targets_snap$n.json" || exit 1
W=$(nproc 2>/dev/null || echo 4)
echo "$(date) listings.sh snap$n, limit $LIMIT, pause $PAUSE"

echo "$(date) 1/4 试探一个物品"
first=$(python3 -c "import csv,sys; print(next(csv.DictReader(open(sys.argv[1], encoding='utf-8-sig')))['market_hash_name'])" "$T")
if ! python3 -m pycson_scan.listings probe --source c5 --name "$first" --limit 20 --pause "$PAUSE" > "$P/listings_probe.txt" 2>&1; then
  echo "试探失败，已停止。把下面这段发给 Claude（里面没有 key）："; cat "$P/listings_probe.txt"; exit 1
fi
if ! grep -q '"listings": [1-9]' "$P/listings_probe.txt"; then
  echo "试探没有拿到挂单，已停止。把下面这段发给 Claude（里面没有 key）："; cat "$P/listings_probe.txt"; exit 1
fi
head -c 600 "$P/listings_probe.txt"; echo

echo "$(date) 2/4 采集逐件挂单"
rm -f "$L"/STOPPED_*.txt
python3 -m pycson_scan.listings collect --source c5 --targets "$T" --out "$L" --limit "$LIMIT" --pause "$PAUSE" \
  --max-age-hours 20 > "$P/listings_collect.json" || { echo "采集出错"; exit 1; }
cat "$P/listings_collect.json"
ls "$L"/STOPPED_*.txt 2>/dev/null && { echo "采集中途停止（见上面的文件名和 $L/errors.log）。修好后再运行一次会接着采。"; tail -5 "$L/errors.log"; exit 1; }

echo "$(date) 3/4 用真实挂单全局求解"
python3 -m pycson_scan.solve --steamdt "$SRC" --listings-dir "$L" --listings-max-age-hours 48 --workers "$W" \
  --out "$P/solve_listings_snap$n.csv" --json "$P/solve_listings_snap$n.contracts.json" \
  --buylist "$P/buylist_listings_snap$n.csv" > "$P/solve_listings_snap$n.json" || { echo "求解出错"; exit 1; }
cat "$P/solve_listings_snap$n.json"; echo

echo "$(date) 4/4 材料行情表"
python3 -m pycson_scan.fodder --steamdt "$SRC" --listings-dir "$L" --out "$P/fodder_snap$n.csv" > "$P/fodder_snap$n.json" || { echo "行情表出错"; exit 1; }
cat "$P/fodder_snap$n.json"; echo
D="${PYCSON_EXPORT_DIR:-$P/export}"
if mkdir -p "$D" 2>/dev/null; then
  cp "$P/solve_listings_snap$n.csv" "$P/solve_listings_snap$n.json" "$P/buylist_listings_snap$n.csv" \
     "$P/fodder_snap$n.csv" "$P/fodder_snap$n.json" "$P/listings_probe.txt" "$D/" 2>/dev/null
fi
echo "$(date) LISTINGS ALL DONE snap$n -> $D"
