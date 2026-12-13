#!/usr/bin/env bash
# EL10 convenience wrapper. The implementation is shared with the historical
# EL9 helper, which supports both AlmaLinux/RHEL 9 and 10.
set -euo pipefail
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec "$HERE/setup-freerdp-el9.sh" "$@"
