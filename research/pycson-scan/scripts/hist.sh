#!/usr/bin/env bash
# History run (v0.6): full K-line download for every weapon skin (about 3.5 hours, resumable), then the backtest
# of blind contracts over the last 365 days (resumable, one file per day), then the report.
# Start:     setsid nohup bash scripts/hist.sh > ~/pycson_prices/hist.log 2>&1 < /dev/null &
# Progress:  bash scripts/hist.sh progress
set -u
cd "$(dirname "$0")/.." || exit 1      # repository root
P="$HOME/pycson_prices"; H="$P/hist"; B="$P/bt1"; mkdir -p "$H"
if [ "${1:-}" = "progress" ]; then
  pgrep -af "hist.sh" | grep -v progress | head -2
  python3 -m pycson_scan.steamdt kline-progress --out "$H"
  python3 -m pycson_scan.backtest progress --out "$B" 2>/dev/null
  tail -2 "$P/hist.log" 2>/dev/null
  exit 0
fi
echo "$(date) kline start"
for i in 1 2 3; do
  python3 -m pycson_scan.steamdt kline-all --out "$H" || exit 1
  [ -f "$H/KLINE_DONE.txt" ] && break
  [ -f "$H/STOPPED_auth.txt" ] && { echo "$(date) KEY REJECTED"; exit 1; }
  [ -f "$H/STOPPED_disk_guard.txt" ] && { echo "$(date) DISK FULL"; exit 1; }
  echo "$(date) kline gaps left, retry $i"
done
K=$(ls -d "$H"/kline/t*_BUFF | head -1)
echo "$(date) kline done -> $K ; calibrate"
python3 -m pycson_scan.calibrate --kline-dir "$K" --out "$P/hold_model.json" > "$P/hold_model.log" 2>&1
echo "$(date) backtest start"
python3 -m pycson_scan.backtest run --kline-dir "$K" --out "$B" --days 365 --step 2 --forward 10 || exit 1
python3 -m pycson_scan.backtest report --out "$B" > "$B/report.log" 2>&1
D="${PYCSON_EXPORT_DIR:-$P/export}"; mkdir -p "$D"
cp "$B/bt_summary.json" "$B/bt_days.csv" "$B/bt_episodes.csv" "$P/hold_model.json" "$H/kline_type.json" "$D/" 2>/dev/null
( cd "$H" && sha256sum kline_type.json > "$D/hist_sha256.txt"; cd "$B" && sha256sum bt_summary.json bt_days.csv bt_episodes.csv >> "$D/hist_sha256.txt" )
echo "$(date) HIST ALL DONE -> $D"
