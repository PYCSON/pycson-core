#!/usr/bin/env bash
# v0.7.3: the round-the-clock board. Reads prices only (SteamDT, one call per minute). Never buys or sells.
#   start:     bash scripts/watch.sh start
#   progress:  bash scripts/watch.sh
#   stop:      bash scripts/watch.sh stop
# The board: $PYCSON_BOARD_DIR/LIVE.html (default ~/pycson_prices/watch_board) (reloads itself every 30 seconds).
# Optional: FILTERS=~/my_filters.json bash scripts/watch.sh start
# It shares the one-call-per-minute SteamDT quota with daily.sh: do not run both. listings.sh (C5) may run alongside.
set -u
cd "$(dirname "$0")/.." || exit 1      # repository root
P="$HOME/pycson_prices"; O="$P/watch"; LOG="$P/watch.log"; M="${PYCSON_BOARD_DIR:-$P/watch_board}"
case "${1:-progress}" in
start)
  if pgrep -f "pycson_scan\.watch" > /dev/null; then echo "看板已经在运行"; exit 0; fi
  if pgrep -f "daily\.sh|pycson_scan\.steamdt collect" > /dev/null; then echo "daily.sh 正在采集（共用每分钟 1 次的额度），等它结束再启动看板"; exit 1; fi
  [ -s "$HOME/.steamdt_key" ] || { echo "没有找到 ~/.steamdt_key"; exit 1; }
  n=0; for d in "$P"/snap*/DONE.txt; do [ -f "$d" ] || continue; k=$(basename "$(dirname "$d")"); k=${k#snap}; case "$k" in *[!0-9]*) continue;; esac; [ "$k" -gt "$n" ] && n=$k; done
  S="$P/snap$n"; [ -f "$S/DONE.txt" ] || { echo "没有找到采完的快照"; exit 1; }
  SRC="$S"; [ -d "${S}_refresh/batches" ] && SRC="$S,${S}_refresh"
  mkdir -p "$O"; rm -f "$O/STOP" "$O"/STOPPED_*.txt
  W=$(nproc 2>/dev/null || echo 4); [ "$W" -gt 12 ] && W=12
  F=""; [ -n "${FILTERS:-}" ] && F="--filters $FILTERS"
  echo "$(date) watch start, base snap$n, workers $W" >> "$LOG"
  setsid nohup python3 -u -m pycson_scan.watch --base "$SRC" --out "$O" --mirror "$M" --workers "$W" $F >> "$LOG" 2>&1 < /dev/null &
  sleep 3
  if pgrep -f "pycson_scan\.watch" > /dev/null; then echo "看板已启动（起点是 snap$n）。约 2 分钟后出第一版：$M/LIVE.html"; else echo "没有启动成功，日志："; tail -5 "$LOG"; fi
  ;;
stop)
  touch "$O/STOP"; echo "已请求停止：当前这一轮结束后退出（最多约 6 分钟）。"
  ;;
*)
  pgrep -af "pycson_scan\.watch" || echo "（看板没有在运行）"
  [ -f "$O/state.json" ] && cat "$O/state.json" && echo
  ls "$O"/STOPPED_*.txt 2>/dev/null
  echo "--- 最近的信号变化 ---"; tail -n 12 "$LOG" 2>/dev/null
  [ -f "$O/errors.log" ] && { echo "--- 最近的错误 ---"; tail -n 3 "$O/errors.log"; }
  ;;
esac
