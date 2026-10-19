#!/bin/bash
# Foreground HDMI recording. Ctrl+C finalizes the MKV container.
set -euo pipefail
VIDEO=${VIDEO:-}
if [ -z "$VIDEO" ]; then
 for x in /sys/class/video4linux/video*; do
  [ -e "$x/name" ] || continue
  if grep -qi 'stream_cif_mipi_id0' "$x/name"; then VIDEO=/dev/$(basename "$x");break;fi
 done
fi
if [ -z "$VIDEO" ]; then
 for x in /sys/class/video4linux/video*; do
  [ -e "$x/name" ] || continue
  if grep -qi hdmirx "$x/name"; then VIDEO=/dev/$(basename "$x");break;fi
 done
fi
[ -n "$VIDEO" ] || { echo 'No HDMI input video device. Check DTB/driver.' >&2;exit 1; }
SUBDEV=${SUBDEV:-}
if [ -z "$SUBDEV" ] && grep -qi stream_cif "/sys/class/video4linux/$(basename "$VIDEO")/name"; then
for x in /sys/class/video4linux/v4l-subdev*; do
 [ -e "$x/name" ] || continue
 if grep -qi LT6911 "$x/name"; then SUBDEV=/dev/$(basename "$x");break;fi
done
fi
TIMING_DEVICE=${SUBDEV:-$VIDEO}
timings=$(LC_ALL=C v4l2-ctl -d "$TIMING_DEVICE" --query-dv-timings)
if [ "${1:-}" = status ]; then
 printf '%s\n' "$timings"
 v4l2-ctl -d "$TIMING_DEVICE" --list-ctrls
 v4l2-ctl -d "$VIDEO" --get-fmt-video
 arecord -l
 exit
fi
mountpoint -q /data || { echo '/data is not mounted; refusing to record onto eMMC.' >&2;exit 1; }
command -v gst-launch-1.0 >/dev/null
width=$(awk '/Active width:/ {print $3}' <<< "$timings")
height=$(awk '/Active height:/ {print $3}' <<< "$timings")
[[ "$width" =~ ^[0-9]+$ && "$height" =~ ^[0-9]+$ ]] || { echo 'No valid input timing.' >&2;exit 1; }
if [ "$width" -gt 1920 ] || [ "$height" -gt 1080 ]; then
 echo "Input ${width}x${height}: the current capture route targets 1080p. Set the source active signal to 1920x1080/60Hz; 4K dual-MIPI capture is not verified." >&2
 exit 2
fi
if [ -n "$SUBDEV" ]; then
 entity=$(cat "/sys/class/video4linux/$(basename "$SUBDEV")/name")
 MEDIA=${MEDIA:-}
 if [ -z "$MEDIA" ]; then
  for m in /dev/media*; do
   if media-ctl -d "$m" -e "$entity" >/dev/null 2>&1; then MEDIA=$m;break;fi
  done
 fi
 [ -n "$MEDIA" ] || { echo 'LT6911 media graph not found.' >&2;exit 1; }
 media-ctl -d "$MEDIA" -V "\"$entity\":0 [fmt:UYVY8_2X8/${width}x${height} field:none]"
 media-ctl -d "$MEDIA" -V "\"rockchip-csi2-dphy0\":0 [fmt:UYVY8_2X8/${width}x${height} field:none]"
 media-ctl -d "$MEDIA" -V "\"rockchip-mipi-csi2\":0 [fmt:UYVY8_2X8/${width}x${height} field:none]"
fi
v4l2-ctl -d "$VIDEO" --set-fmt-video="width=$width,height=$height,pixelformat=NV12"
mkdir -p /data/recordings
FILE=${1:-/data/recordings/hdmi-$(date +%Y%m%d-%H%M%S).mkv}
test ! -e "$FILE"
FPS=${FPS:-30}
[[ "$FPS" =~ ^[0-9]+$ ]] && [ "$FPS" -ge 1 ] && [ "$FPS" -le 60 ] || exit 2
encoder=(x264enc tune=zerolatency speed-preset=ultrafast bitrate=8000 key-int-max=60)
format=I420
if gst-inspect-1.0 mpph264enc >/dev/null 2>&1; then encoder=(mpph264enc);format=NV12;fi
pipeline=(matroskamux name=mux '!' filesink "location=$FILE" v4l2src "device=$VIDEO" '!' "video/x-raw,format=NV12,width=$width,height=$height" '!' queue '!' videoconvert '!' videorate drop-only=true '!' "video/x-raw,format=$format,framerate=$FPS/1" '!' "${encoder[@]}" '!' h264parse '!' queue '!' mux.)
if [ "${AUDIO:-0}" = 1 ]; then
 [ -n "${AUDIO_DEVICE:-}" ] || { echo 'Set AUDIO_DEVICE to the verified HDMI input capture card.' >&2;exit 2; }
 gst-inspect-1.0 alsasrc >/dev/null 2>&1 || { echo 'Install gstreamer1.0-alsa for audio capture.' >&2;exit 2; }
 AUDIO_RATE=${AUDIO_RATE:-48000}
 case "$AUDIO_RATE" in 32000|44100|48000|96000) ;; *) echo 'Unsupported AUDIO_RATE.' >&2;exit 2;; esac
 pipeline+=(alsasrc "device=$AUDIO_DEVICE" '!' "audio/x-raw,format=S16LE,rate=$AUDIO_RATE,channels=2" '!' audioconvert '!' audioresample '!' avenc_aac '!' queue '!' mux.)
fi
printf 'Recording to %s; Ctrl+C to stop.\n' "$FILE"
exec gst-launch-1.0 -e "${pipeline[@]}"
