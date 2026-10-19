#!/bin/bash
set -eu
stamp=/var/lib/honghe/audio-initialized
[ ! -e "$stamp" ] || exit 0
card=
for path in /proc/asound/card*/id; do
 [ -f "$path" ] || continue
 if grep -q es8316 "$path"; then card=$(basename "$(dirname "$path")");card=${card#card};break;fi
done
[ -n "$card" ] || exit 0
for pair in 'Headphone|60% unmute' 'DAC|75%' 'Headphone Mixer|60%' 'hp switch|on' 'Left Headphone Mixer Left DAC|on' 'Right Headphone Mixer Right DAC|on'; do
 control=${pair%%|*};value=${pair#*|}
 read -ra args <<< "$value"
 amixer -q -c "$card" sset "$control" "${args[@]}"
done
alsactl store || true
mkdir -p /var/lib/honghe
touch "$stamp"
