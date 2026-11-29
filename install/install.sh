#!/bin/sh
# Install or upgrade Portsmith for the current user.
set -eu
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
. "$here/bootstrap.sh"
action=${PORTSMITH_SETUP_ACTION:-install}
for option in "$@"; do
    case "$option" in
        --no-bootstrap) export PORTSMITH_NO_BOOTSTRAP=1 ;;
        *) boot_error "Unknown installer option: $option" ;;
    esac
done
if ! python=$(find_python); then
    if [ "$action" != install ]; then
        boot_error "Use a working Python 3.9 or newer to remove Portsmith."
        exit 1
    fi
    python=$(bootstrap_python) || exit 1
fi
if [ "$action" = uninstall ]; then
    "$python" -I "$here/portsmith_setup.py" uninstall
    uninstall_bootstrap
else
    exec "$python" -I "$here/portsmith_setup.py" "$action"
fi
