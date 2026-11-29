# Bootstrap functions for the extracted installer and the release entry point.
UV_VERSION=0.13.10
PYTHON_SERIES=3.13
BOOT_MARKER=Portsmith-managed-Python-v1

boot_error() { printf '%s\n' "$*" >&2; return 1; }

boot_path() {
    case "$(uname -s)" in
        Darwin) printf '%s\n' "$HOME/Library/Application Support/Mission Control Next/bootstrap-python" ;;
        Linux) printf '%s\n' "${XDG_DATA_HOME:-$HOME/.local/share}/mission-control-next/bootstrap-python" ;;
        *) boot_error "This installer supports macOS and Linux." ;;
    esac
}

own_bootstrap() {
    [ -d "$1" ] && [ ! -L "$1" ] && [ -f "$1/owner" ] && [ ! -L "$1/owner" ] &&
        [ "$(cat "$1/owner")" = "$BOOT_MARKER" ]
}

managed_python() {
    own_bootstrap "$1" && [ -f "$1/interpreter" ] && [ ! -L "$1/interpreter" ] || return 1
    IFS= read -r relative < "$1/interpreter" || return 1
    case "$relative" in
        python/*) case "/$relative/" in */../*|*/./*) return 1 ;; esac ;;
        *) return 1 ;;
    esac
    [ -x "$1/$relative" ] && printf '%s\n' "$1/$relative"
}

try_python() {
    location=$(command -v "$1") || return 1
    if [ "$location" = /usr/bin/python3 ] && [ "$(uname -s)" = Darwin ] &&
        ! /usr/bin/xcode-select -p >/dev/null 2>&1; then return 1; fi
    "$1" -I -c 'import ensurepip, sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1
}

find_python() {
    boot=$(boot_path) || return 1
    if python=$(managed_python "$boot") && try_python "$python"; then
        printf '%s\n' "$python"
        return
    fi
    for python in "${PORTSMITH_PYTHON:-}" python3 python3.14 python3.13 python3.12 python3.11 python3.10 python3.9 python; do
        if [ -n "$python" ] && try_python "$python"; then
            printf '%s\n' "$(command -v "$python")"
            return
        fi
    done
    return 1
}

fetch_https() {
    if command -v curl >/dev/null 2>&1; then
        curl --proto '=https' --proto-redir '=https' --tlsv1.2 -fsSL "$1" -o "$2"
    elif command -v wget >/dev/null 2>&1; then
        wget --https-only -q "$1" -O "$2"
    else
        boot_error "Install curl or wget to download Portsmith's private Python."
    fi
}

check_sha256() {
    if command -v sha256sum >/dev/null 2>&1; then
        hash=$(sha256sum < "$1") || return 1
    else
        hash=$(shasum -a 256 < "$1") || return 1
    fi
    [ "${hash%% *}" = "$2" ]
}

uv_asset() {
    case "$(uname -m)" in
        arm64|aarch64) cpu=aarch64 ;;
        x86_64|amd64) cpu=x86_64 ;;
        *) boot_error "This installer supplies Python for x64 and ARM64 computers."; return 1 ;;
    esac
    case "$(uname -s)" in
        Darwin) target=$cpu-apple-darwin ;;
        Linux)
            case "$(ldd --version 2>&1 || :)" in *musl*) libc=musl ;; *) libc=gnu ;; esac
            target=$cpu-unknown-linux-$libc ;;
        *) boot_error "This installer supplies Python for macOS and Linux."; return 1 ;;
    esac
    # GitHub release asset SHA-256 for uv 0.13.10. Never run a downloaded checksum file.
    case "$target" in
        aarch64-apple-darwin) digest=e419bf07533bdbf48795fc793601c834dd79db57a8c49ce8e25cfe3a8639958d ;;
        x86_64-apple-darwin) digest=153e03197588204c04fc4c81cc4bafbfa4280222a385e4ee36a87aeec0ae63b4 ;;
        aarch64-unknown-linux-gnu) digest=14590f644805a6234ffe071154340669e38137f38e60aa9629690119704107d2 ;;
        x86_64-unknown-linux-gnu) digest=bf65ac1a0af10f92c522d91ac096c7c0a39657647b155577e7836c2cbbb4526c ;;
        aarch64-unknown-linux-musl) digest=68174084fe40b6300361c5b2038066120dc62c92920c22a0f31f6fc74b066b57 ;;
        x86_64-unknown-linux-musl) digest=5597970380083a340b7983af05a84824b4db1c62b7059c796935b7fd6dc95fd2 ;;
    esac
}

bootstrap_python() (
    if [ "${PORTSMITH_NO_BOOTSTRAP:-0}" = 1 ]; then
        boot_error "No usable Python was found and the Portsmith Python download was declined."
        return 1
    fi
    uv_asset || return 1
    boot=$(boot_path) || return 1
    if [ -e "$boot" ] || [ -L "$boot" ]; then
        boot_error "Portsmith's private Python folder already exists and cannot be used."
        return 1
    fi
    url="https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-$target.tar.gz"
    printf 'Portsmith will download uv %s and a private Python %s from Astral releases on GitHub (use --no-bootstrap to decline).\n' "$UV_VERSION" "$PYTHON_SERIES" >&2
    temporary=$(mktemp -d) || return 1
    owned=no
    ready=no
    trap 'rm -rf "$temporary"; if [ "$owned" = yes ] && [ "$ready" = no ]; then rm -rf "$boot"; fi' EXIT
    trap 'exit 1' HUP INT TERM
    fetch_https "$url" "$temporary/uv.tar.gz" || return 1
    if ! check_sha256 "$temporary/uv.tar.gz" "$digest"; then
        boot_error "The uv download did not match its reviewed SHA-256."
        return 1
    fi
    tar -xzf "$temporary/uv.tar.gz" -C "$temporary" "uv-$target/uv" || return 1
    uv=$temporary/uv-$target/uv
    mkdir -p "$(dirname "$boot")" && (umask 077; mkdir "$boot") || return 1
    owned=yes
    printf '%s\n' "$BOOT_MARKER" > "$boot/owner" || return 1
    boot=$(cd "$boot" && pwd -P) || return 1
    run_uv() {
        env -i PATH="$PATH" HOME="$HOME" HTTPS_PROXY="${HTTPS_PROXY:-${https_proxy:-}}" \
            NO_PROXY="${NO_PROXY:-${no_proxy:-}}" \
            UV_PYTHON_INSTALL_DIR="$boot/python" UV_PYTHON_BIN_DIR="$temporary/bin" \
            UV_PYTHON_CACHE_DIR="$temporary/python-cache" UV_CACHE_DIR="$temporary/cache" \
            "$uv" --no-config --no-progress "$@"
    }
    run_uv python install --no-bin "$PYTHON_SERIES" >&2 || return 1
    found=$(run_uv python find --managed-python --no-python-downloads "$PYTHON_SERIES") || return 1
    case "$found" in
        "$boot"/python/*) ;;
        *) boot_error "The Python download did not return an interpreter in Portsmith's private folder."; return 1 ;;
    esac
    try_python "$found" || return 1
    printf '%s\n' "${found#"$boot"/}" > "$boot/interpreter" || return 1
    ready=yes
    printf '%s\n' "$found"
)

uninstall_bootstrap() {
    boot=$(boot_path) || return 1
    if own_bootstrap "$boot"; then
        rm -rf "$boot"
        printf 'Removed %s\n' "$boot"
    fi
}
