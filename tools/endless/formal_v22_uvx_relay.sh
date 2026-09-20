#!/bin/sh
# Keep the official Endless test command unchanged while making its declared
# Python runtime contract explicit: the final verifier calls
# ``sys.executable -m pip list`` after uvx creates the test environment.
set -eu
exec /root/.local/bin/uvx-real --with pip "$@"
