#!/usr/bin/env bash
# Ubuntu / Linux Mint / Debian. Run as your desktop user, without sudo.
set -euo pipefail
trap 'printf "Installation failed at line %s. Read the error above and rerun this script.\n" "$LINENO" >&2' ERR

mode=${1:-both}
case "$mode" in
    client|server|both) ;;
    -h|--help) printf 'Usage: bash install-linux.sh [both|client|server]\n'; exit 0 ;;
    *) printf 'Use both, client or server.\n' >&2; exit 2 ;;
esac
if [[ $# -gt 1 ]]; then printf 'Too many arguments.\n' >&2; exit 2; fi
if [[ -n ${SUDO_USER:-} && $EUID -eq 0 ]]; then
    printf 'Run without sudo: bash install-linux.sh %s\n' "$mode" >&2
    exit 1
fi
source_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
if ! command -v apt-get >/dev/null || ! command -v dpkg-query >/dev/null; then
    printf 'This installer supports Ubuntu, Linux Mint and Debian (apt).\n' >&2
    exit 1
fi

packages=(python3)
if [[ $mode != server ]]; then packages+=(python3-venv python3-tk); fi
if [[ $mode != client ]]; then packages+=(build-essential cmake); fi
missing=()
for package in "${packages[@]}"; do
    if [[ $(dpkg-query -W -f='${Status}' "$package" 2>/dev/null || true) != 'install ok installed' ]]; then
        missing+=("$package")
    fi
done
if ((${#missing[@]})); then
    admin=()
    if [[ $EUID -ne 0 ]]; then admin=(sudo); fi
    printf 'Installing system packages: %s\n' "${missing[*]}"
    "${admin[@]}" apt-get update
    "${admin[@]}" apt-get install -y "${missing[@]}"
fi
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else "Python 3.10+ is required.")'

install_dir=${XDG_DATA_HOME:-$HOME/.local/share}/tictactoe
bin_dir=$HOME/.local/bin
desktop_dir=${XDG_DATA_HOME:-$HOME/.local/share}/applications
mkdir -p -- "$install_dir" "$bin_dir" "$desktop_dir"
stage=$(mktemp -d "$install_dir/.install-XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
mkdir "$stage/app"
# Retain an installed component when updating only the client or only the server.
if [[ -d $install_dir/app ]]; then cp -R -- "$install_dir/app/." "$stage/app/"; fi

if [[ $mode != server ]]; then
    python3 -m venv "$install_dir/.venv"
    "$install_dir/.venv/bin/python" -m pip install -r "$source_dir/client/requirements.txt"
    "$install_dir/.venv/bin/python" -c 'import tkinter, customtkinter; from PIL import ImageTk'
    mkdir -p "$stage/app/client"
    cp -- "$source_dir"/client/*.py "$source_dir/client/requirements.txt" "$stage/app/client/"
    cp -R -- "$source_dir/client/assets" "$stage/app/client/"
fi
if [[ $mode != client ]]; then
    cmake -S "$source_dir/server" -B "$stage/build" -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF
    cmake --build "$stage/build" --parallel 2
    mkdir -p "$stage/app/server" "$install_dir/server-data"
    cp -- "$stage/build/TicTacToeServer" "$stage/app/server/"
    if [[ ! -e $install_dir/server-data/config.txt ]]; then
        cp -- "$source_dir/server/config.txt" "$install_dir/server-data/config.txt"
    fi
fi
if [[ -d $install_dir/app ]]; then
    previous=$(mktemp -d "$install_dir/previous-XXXXXX")
    mv -- "$install_dir/app" "$previous/app"
    printf 'Previous application saved in %s\n' "$previous/app"
fi
mv -- "$stage/app" "$install_dir/app"

desktop_entry() {
    local name=$1 launcher=$2 terminal=$3 filename=$4 escaped
    escaped=${launcher//\\/\\\\}
    escaped=${escaped//\"/\\\"}
    escaped=${escaped//\`/\\\`}
    escaped=${escaped//\$/\\\$}
    escaped=${escaped//%/%%}
    cat > "$desktop_dir/$filename.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=$name
Exec="$escaped"
Icon=applications-games
Terminal=$terminal
Categories=Game;BoardGame;
EOF
}
if [[ $mode != server ]]; then
    {
        printf '#!/usr/bin/env bash\nset -e\nAPP_DIR=%q\n' "$install_dir"
        cat <<'EOF'
if [[ -z ${DISPLAY:-} && -z ${WAYLAND_DISPLAY:-} ]]; then
    printf 'Open Tic Tac Toe from a graphical desktop session.\n' >&2
    exit 1
fi
exec "$APP_DIR/.venv/bin/python" "$APP_DIR/app/client/app.py" "$@"
EOF
    } > "$bin_dir/tictactoe"
    chmod +x "$bin_dir/tictactoe"
    desktop_entry 'Tic Tac Toe' "$bin_dir/tictactoe" false tictactoe
    printf '\nClient: %s\nOr open Tic Tac Toe in your applications menu.\n' "$bin_dir/tictactoe"
fi
if [[ $mode != client ]]; then
    {
        printf '#!/usr/bin/env bash\nset -e\nAPP_DIR=%q\n' "$install_dir"
        cat <<'EOF'
cd -- "$APP_DIR/server-data"
printf 'Tic Tac Toe server. Config: %s/config.txt\nStop: Ctrl+C\nServer addresses: ' "$PWD"
hostname -I || true
exec "$APP_DIR/app/server/TicTacToeServer"
EOF
    } > "$bin_dir/tictactoe-server"
    chmod +x "$bin_dir/tictactoe-server"
    desktop_entry 'Tic Tac Toe Server' "$bin_dir/tictactoe-server" true tictactoe-server
    printf '\nServer: %s\nDefault: TCP 5000. Leave its terminal open while playing.\n' "$bin_dir/tictactoe-server"
fi
printf '\nInstalled. Your guest identity and existing server configuration were retained.\n'
