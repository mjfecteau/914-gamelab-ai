#!/bin/bash
# Start only the reviewed GameLab operator as a bounded transient root unit.
set -euo pipefail
umask 077
if [[ $# -lt 3 || "$1" != "--output-root" ]]; then
    printf '%s\n' 'Usage: start_qwen_background.sh --output-root PRIVATE_DIR -- OPERATOR_ARGUMENTS...'
    exit 2
fi
gamelab_output_root="$2"
shift 2
if [[ "${1:-}" != "--" ]]; then exit 2; fi
shift
if [[ "$(id -u)" == 0 ]]; then
    printf '%s\n' 'Run this launcher as the account owner; sudo authenticates the transient job.' >&2
    exit 2
fi
if [[ "$(uname -s)" != Linux ]]; then
    printf '%s\n' 'Run this Linux launcher on the verified MSI host.' >&2
    exit 2
fi
gamelab_script_dir="$(cd "$(dirname "$0")" && pwd)"
gamelab_owner="$(id -un)"
gamelab_run_id="$(date -u +%Y%m%dT%H%M%SZ)-$$"
gamelab_unit="gamelab-qwen-baseline-$gamelab_run_id"
mkdir -p "$gamelab_output_root"
gamelab_output_root="$(cd "$gamelab_output_root" && pwd)"
gamelab_console="$gamelab_output_root/operator-$gamelab_run_id.log"
: > "$gamelab_console"
# Authentication happens in the owner's terminal. No password is captured.
sudo systemd-run --quiet --collect --unit="$gamelab_unit" \
    --setenv="SUDO_USER=$gamelab_owner" --property=Type=exec \
    --property=MemoryMax=1073741824 --property=MemorySwapMax=0 \
    --property=RuntimeMaxSec=10800 --property=TimeoutStopSec=120 \
    --property=UMask=0077 --property="StandardOutput=append:$gamelab_console" \
    --property="StandardError=append:$gamelab_console" \
    /usr/bin/python3 "$gamelab_script_dir/run_qwen_baseline_window.py" "$@" \
    --execute --output "$gamelab_output_root/$gamelab_run_id"
printf '%s\n' "Started: $gamelab_unit" "Private output: $gamelab_output_root/$gamelab_run_id" \
    'The job survives SSH disconnects. This creates no enabled startup service or account permission grant.'
