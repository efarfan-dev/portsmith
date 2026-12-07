#!/bin/sh
# click this file on Linux or run it in a terminal.
set -eu
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
exec /bin/sh "$here/install/install.sh" "$@"
