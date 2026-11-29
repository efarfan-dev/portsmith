#!/bin/sh
# Remove what install/install.sh added:   sh install/uninstall.sh
# Your saved checks, settings and sign-ins stay in the data folder; the last lines say where.
set -eu
PORTSMITH_SETUP_ACTION=uninstall exec /bin/sh "$(CDPATH= cd -- "$(dirname "$0")" && pwd)/install.sh"
