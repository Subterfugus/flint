#!/bin/bash
# Flint update @DATE@, for a Flint stick already in use. In a terminal on Flint:
#
#     sudo bash flint-update-@DATE@.run            install it
#     sudo bash flint-update-@DATE@.run --check    only say what it would do
#
# (tools/release/make-update.sh made this: the few lines here, then the packages. They
# check the packages, unpack them and start the program among them that does the work.)
# On a stick with Flint's key, the stick's own /usr/lib/flint/update-from-file first
# checks this file's signature (flint-update-@DATE@.run.sig, next to it).
set -u
umask 022
args=()
for a in "$@"; do
    case $a in --check|--without-signature) args+=("$a") ;; *) echo "usage: sudo bash $0 [--check]"; exit 2 ;; esac
done
[ "$(id -u)" = 0 ] || { echo "This needs your password. Start it like this:  sudo bash $0"; exit 1; }
[ -r /etc/flint/build-info ] || { echo "This isn't a Flint stick, so the update isn't for it. Nothing was changed."; exit 1; }
# Not checked yet, and the stick can check: let it.
if [ -z "${FLINT_UPDATE_CHECKED:-}" ] && [ -s /usr/share/keyrings/flint-archive-keyring.pgp ] \
    && /usr/lib/flint/update-from-file --can-check-files 2>/dev/null; then
    exec /usr/lib/flint/update-from-file "$0" ${args[@]+"${args[@]}"}
fi
line=$(grep -anm 1 '^#--- the packages follow ---$' "$0" | cut -d: -f1)
dir=$(mktemp -d /var/tmp/flint-update.XXXXXX) || exit 1
tail -n +$((line + 1)) -- "$0" > "$dir/payload.tar"
if [ "$(sha256sum "$dir/payload.tar" | cut -d' ' -f1)" != "@SUM@" ]; then
    rm -rf "${dir:?}"
    echo "This file is damaged, or it wasn't copied completely. Copy it to the laptop again. Nothing was changed."
    exit 1
fi
if ! mkdir "$dir/update" || ! tar -x --no-same-owner -f "$dir/payload.tar" -C "$dir/update"; then
    rm -rf "${dir:?}"
    echo "Your Flint stick is too full for this update. Nothing was changed."
    exit 1
fi
rm -f "$dir/payload.tar"
# (So that the stick knows this file again, after a power cut: update-from-file.)
FLINT_UPDATE_SUM=$(sha256sum < "$0" | cut -d' ' -f1)
export FLINT_UPDATE_SUM

if [ ! -d /run/systemd/system ]; then
    bash "$dir/update/update-from-file" "$dir/update" ${args[@]+"${args[@]}"}
    status=$?
    rm -rf "${dir:?}"
    exit "$status"
fi
# As a job of its own: closing this window, or signing out, then doesn't cut the
# installation off half-way. This window only shows what the job says. Meanwhile the PC
# doesn't go to sleep or switch off by itself.
: > "$dir/says"
systemd-run --quiet --collect --wait --unit=flint-update-from-file --service-type=exec \
    --property="StandardOutput=append:$dir/says" --property=StandardError=journal --property=TimeoutStopSec=infinity --property=KillMode=mixed \
    --setenv=PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin --setenv=FLINT_UPDATE_SUM="$FLINT_UPDATE_SUM" \
    systemd-inhibit --what=shutdown:sleep:idle:handle-lid-switch --mode=block --who=Flint --why="Flint is being updated" \
    bash -c 'd=$1; shift; bash "$d/update/update-from-file" "$d/update" "$@"; s=$?; rm -rf "${d:?}/update"; exit "$s"' \
    flint-update "$dir" ${args[@]+"${args[@]}"} 2>/dev/null &
job=$!
tail -n +1 -f --pid="$job" "$dir/says"
wait "$job"
status=$?
if [ ! -s "$dir/says" ]; then
    echo "The update couldn't be started. Is it already running in another window? Nothing was changed by this one."
fi
rm -rf "${dir:?}"
exit "$status"
#--- the packages follow ---
