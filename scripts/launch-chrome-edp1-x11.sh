#!/usr/bin/env bash
set -euo pipefail
export DISPLAY="${DESKDIVE_X11_DISPLAY:-:1}"
PROFILE="${CHROME_USER_DATA_DIR:-$HOME/.config/google-chrome}"
MX="${HITL_MONITOR_X:-1920}"
MY="${HITL_MONITOR_Y:-0}"
MW="${HITL_MONITOR_W:-1920}"
MH="${HITL_MONITOR_H:-1080}"
URL="${1:-about:blank}"
CHROME=""
for c in google-chrome google-chrome-stable chromium chromium-browser; do
  command -v "$c" >/dev/null 2>&1 && CHROME=$c && break
done
[[ -n "$CHROME" ]] || { echo "Chrome não encontrado" >&2; exit 1; }
echo "Encerrando Chrome existente…"
killall -TERM chrome 2>/dev/null || true
for _ in $(seq 1 24); do
  pgrep -f '/opt/google/chrome/chrome ' >/dev/null 2>&1 || break
  sleep 0.25
done
pgrep -f '/opt/google/chrome/chrome ' >/dev/null 2>&1 && killall -KILL chrome 2>/dev/null || true
sleep 0.5
echo "Abrindo X11 eDP-1 perfil pessoal"
"$CHROME" --ozone-platform=x11 --user-data-dir="$PROFILE" \
  --window-position="${MX},${MY}" --window-size="${MW},${MH}" \
  --no-first-run --no-default-browser-check "$URL" >/dev/null 2>&1 &
command -v xdotool >/dev/null 2>&1 || exit 0
main_wid=""
for _ in $(seq 1 30); do
  sleep 0.4
  while read -r wid; do
    [[ "$wid" =~ ^[0-9]+$ ]] || continue
    geom=$(xdotool getwindowgeometry "$wid" 2>/dev/null || true)
    w=$(echo "$geom" | awk '/Geometry:/{print $2}' | cut -dx -f1)
    h=$(echo "$geom" | awk '/Geometry:/{print $2}' | cut -dx -f2)
    [[ -n "$w" && -n "$h" && "$w" -gt 200 && "$h" -gt 200 ]] && main_wid=$wid && break 2
  done < <(xdotool search --class google-chrome 2>/dev/null || true)
done
[[ -n "$main_wid" ]] || { echo "janela X11 não encontrada" >&2; exit 2; }
while read -r wid; do
  [[ "$wid" =~ ^[0-9]+$ ]] || continue
  geom=$(xdotool getwindowgeometry "$wid" 2>/dev/null || true)
  w=$(echo "$geom" | awk '/Geometry:/{print $2}' | cut -dx -f1)
  h=$(echo "$geom" | awk '/Geometry:/{print $2}' | cut -dx -f2)
  [[ -z "$w" || "$w" -lt 200 ]] && continue
  xdotool windowmove --sync "$wid" "$MX" "$MY"
  xdotool windowsize --sync "$wid" "$MW" "$MH"
done < <(xdotool search --class google-chrome 2>/dev/null || true)
xdotool windowactivate --sync "$main_wid"
echo "OK wid=$main_wid $(xdotool getwindowname "$main_wid" 2>/dev/null)"
xdotool getwindowgeometry "$main_wid" 2>/dev/null | tr '\n' ' '
echo