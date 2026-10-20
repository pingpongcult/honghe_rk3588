#!/bin/sh
# Use Mali GLES/GBM for one application without replacing system Mesa libraries.
set -eu
if [ "$#" -eq 0 ]; then
    echo 'Usage: honghe-mali COMMAND [ARG...]' >&2
    exit 64
fi
export LD_LIBRARY_PATH="/opt/honghe/libmali${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "$@"
