#!/bin/sh
# Install Portsmith for you on macOS or Linux:   sh install/install.sh
# Run it again after an update to upgrade; your saved checks stay where they are.
# It finds a Python 3.9 or newer and hands over to install/portsmith_setup.py, which puts
# Portsmith in its own environment (never the system Python) and writes a "portsmith" command.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
action=${PORTSMITH_SETUP_ACTION:-install}
for python in ${PORTSMITH_PYTHON:-} python3 python3.13 python3.12 python3.11 python3.10 python3.9 python; do
    command -v "$python" >/dev/null 2>&1 || continue
    if "$python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
        exec "$python" -I "$here/portsmith_setup.py" "$action"
    fi
done
echo "Portsmith needs Python 3.9 or newer, and none was found." >&2
echo "Install one from https://www.python.org/downloads/ (or your package manager), then run this again." >&2
exit 1
