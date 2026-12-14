#!/usr/bin/env bash
# Backtest v2 (v0.6.2): reads the K-lines already on disk (no network, no API quota), so it can run while
# daily.sh is collecting. Two depth scenarios x every day of the last year, in parallel.
# Start:     setsid nohup bash scripts/bt2.sh > ~/pycson_prices/bt2.log 2>&1 < /dev/null &
# Progress:  bash scripts/bt2.sh progress
# Workers:   first argument (default 8), e.g.  bash bt2.sh 12
set -u
cd "$(dirname "$0")/.." || exit 1      # repository root
P="$HOME/pycson_prices"; B="$P/bt2"
if [ "${1:-}" = "progress" ]; then
  pgrep -af "bt2.sh" | grep -v progress | head -1
  python3 -m pycson_scan.backtest progress --out "$B"
  tail -2 "$P/bt2.log" 2>/dev/null
  exit 0
fi
K=$(ls -d "$P"/hist/kline/t*_BUFF 2>/dev/null | head -1)
[ -n "$K" ] || { echo "$(date) no K-line folder under $P/hist/kline"; exit 1; }
echo "$(date) backtest v2 start, workers ${1:-8}, klines $K"
python3 -m pycson_scan.backtest run --kline-dir "$K" --out "$B" --days 365 --step 1 --forward 10 --workers "${1:-8}" || exit 1
[ -f "$B/BT_DONE.txt" ] || { echo "$(date) backtest incomplete: run the same line again to resume"; exit 1; }
python3 -m pycson_scan.backtest report --out "$B" > "$B/report.log" 2>&1 || { cat "$B/report.log"; exit 1; }
D="${PYCSON_EXPORT_DIR:-$P/export}"; mkdir -p "$D"
cp "$B/bt2_summary.json" "$B/bt2_days.csv" "$B/bt2_families.csv" "$B/bt2_months.csv" "$D/"
( cd "$B" && sha256sum bt2_summary.json bt2_days.csv bt2_families.csv bt2_months.csv > "$D/bt2_sha256.txt" )
echo "$(date) BT2 ALL DONE -> $D"
