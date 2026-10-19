#!/bin/bash
# Executed by the Armbian framework inside this pipeline's image chroot.
set -eu
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends network-manager alsa-utils ethtool ffmpeg v4l-utils \
    gstreamer1.0-tools gstreamer1.0-alsa \
    gstreamer1.0-libav gstreamer1.0-plugins-base gstreamer1.0-plugins-good \
    gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly
