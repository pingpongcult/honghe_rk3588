#!/bin/bash
set -eu
stamp=/var/lib/honghe/audio-initialized
card=
for attempt in {1..20}; do
 for path in /proc/asound/card*/id; do
  [ -f "$path" ] || continue
  if grep -qiE 'es8316|HongHeES8336' "$path"; then card=$(basename "$(dirname "$path")");card=${card#card};break;fi
 done
 [ -z "$card" ] || break
 sleep 1
done
[ -n "$card" ] || { echo 'HongHe analog card did not appear within 20 seconds' >&2; exit 1; }
if grep -q HongHeES8336 "/proc/asound/card$card/id"; then
 if [ -e "$stamp" ] && [ -s /var/lib/alsa/asound.state ]; then
  alsactl restore HongHeES8336
  exit 0
 fi
 amixer -q -c "$card" sset 'Headphone' 100%
 amixer -q -c "$card" sset 'Headphone Mixer' 30%
 amixer -q -c "$card" sset 'DAC' 90%
 amixer -q -c "$card" sset 'Left Headphone Mixer Left DAC' on
 amixer -q -c "$card" sset 'Right Headphone Mixer Right DAC' on
 alsactl store HongHeES8336
 mkdir -p /var/lib/honghe
 touch "$stamp"
 exit 0
fi
[ ! -e "$stamp" ] || exit 0
for pair in 'Headphone|60% unmute' 'DAC|75%' 'Headphone Mixer|60%' 'hp switch|on' 'Left Headphone Mixer Left DAC|on' 'Right Headphone Mixer Right DAC|on'; do
 control=${pair%%|*};value=${pair#*|}
 read -ra args <<< "$value"
 amixer -q -c "$card" sset "$control" "${args[@]}"
done
alsactl store || true
mkdir -p /var/lib/honghe
touch "$stamp"
