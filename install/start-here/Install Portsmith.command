#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
exec /bin/sh "$here/install/install.sh" "$@"
