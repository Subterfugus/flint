# Shared by flint-updates' programs (sh): . /usr/lib/flint/updates-lib.sh
# (docs/design/updates-and-recovery.md). It only defines things.

UPD=/var/lib/flint/updates
NOTICES=$UPD/notices
RUN=/run/flint

# PackageKit's own files. (The misspelt name is PackageKit's.)
TRIGGER=/system-update
PREPARED=/var/lib/PackageKit/prepared-update
ACTION=/var/lib/PackageKit/offline-update-action
RESULTS=/var/lib/PackageKit/offline-update-competed

# Flint's own:
COPY=$UPD/prepared-update       # PackageKit forgets its list easily; this stays
AFTER=$UPD/after                # "reboot" or "power-off": what to do after installing
REARM=$UPD/rearm                # the updates wait for the next restart
CHOSEN=$UPD/chosen              # the person chose to have them installed at this start
MARKER=$UPD/dpkg-running        # dpkg is at work (or was, when the power went)
FAST=$UPD/fast                  # ... without waiting for the stick after every file
FAST_CONF=/etc/apt/apt.conf.d/95flint-fast
CHECK_LIST=$UPD/check-list      # the packages whose files must be checked while FAST is there
ONLINE=$UPD/repair-online       # the repair needs the internet
NEED_START=$UPD/need-start      # an update changed the start-up files; holds that boot's ID
UNDONE=$UPD/undone              # written by flint-undo-swap: which copy came back
UNDONE_SEEN=$UPD/undone-seen    # after-undo began with that one (and it's not finished)
UNDO_REQUEST=$UPD/undo-requested  # Undo from the Start menu: the copy Flint restarts into
UNDO_FAILED=$UPD/undo-failed   # written in the initramfs: that Undo didn't happen
PENDING_COPY=$UPD/pending-copy  # the undo copy from before everything that still needs a full start
COPIES=/.snapshots/updates      # the undo copies
DPKG_INFO=/var/lib/dpkg/info

MiB=1048576
GiB=1073741824

# Debian's shim-signed refuses to install when the PC's Secure Boot list lacks
# its certificate. Flint's stick goes from PC to PC, so this PC must not
# decide that: see dpkg-path/mokutil. (apt gets the same path from
# /etc/apt/apt.conf.d/80flint-updates.)
PATH=/usr/lib/flint/dpkg-path:/usr/sbin:/usr/bin:/sbin:/bin
export PATH

. /usr/lib/flint/boot-lib.sh

say() { echo "flint-updates: $*" >&2; }

# Named places where the power-cut tests stop the PC (test images only, UP §14).
test_point() { [ ! -x /usr/lib/flint/test-point ] || /usr/lib/flint/test-point "$1"; }

# write_file FILE TEXT: in one step, so that a power cut leaves the old or the new file.
write_file() {
    mkdir -p "$(dirname "$1")" || return 1
    printf '%s\n' "$2" > "$1.new" && chmod 0644 "$1.new" && sync "$1.new" && mv -f "$1.new" "$1"
}

# ---- The start-up screen ------------------------------------------------------------
splash_mode() { timeout 5 plymouth change-mode "--$1" 2>/dev/null || :; }
splash()      { timeout 5 plymouth display-message --text="$1" 2>/dev/null || :; }

# The line of text during something long: update-progress keeps it moving.
# (Repairs tell systemctl to do nothing, SYSTEMD_OFFLINE; here it must act.)
PROGRESS=$RUN/update-progress
progress_stage() {      # progress_stage TEXT: what is being done now
    rm -f "${PROGRESS:?}/percent"
    [ ! -d "$PROGRESS" ] || { echo "$1" > "$PROGRESS/stage.new" && mv -f "$PROGRESS/stage.new" "$PROGRESS/stage"; }
}
progress_start() {      # progress_start MODE TEXT
    splash_mode "$1"
    splash "$2. Please don't unplug Flint or turn off the computer."
    mkdir -p "$PROGRESS"
    progress_stage "$2"
    env -u SYSTEMD_OFFLINE systemctl --no-block start flint-update-progress.service 2>/dev/null || :
}
progress_stop() {
    rm -rf "${PROGRESS:?}"
    env -u SYSTEMD_OFFLINE timeout 20 systemctl stop flint-update-progress.service 2>/dev/null || :
}

# For the log: how long each part of an update took on this stick.
TIMES=$RUN/update-times
time_note() { echo "$1 $(cut -d. -f1 /proc/uptime)" >> "$TIMES"; }

# ---- Notices, shown by flint-health ----------------------------------------------------
# notice ID [NAME VALUE]...     (the file is named after the ID)
notice() {
    _id=$1 _args=""
    shift
    while [ $# -ge 2 ]; do
        case $2 in
            [0-9]|[1-9][0-9]|[1-9][0-9][0-9]|[0-9].[0-9]|[1-9][0-9].[0-9]|[1-9][0-9][0-9].[0-9]) _value=$2 ;;
            *) _value="\"$(printf '%s' "$2" | tr -d '"\\' | tr -d '[:cntrl:]')\"" ;;
        esac
        _args="$_args${_args:+, }\"$1\": $_value"
        shift 2
    done
    write_file "$NOTICES/$_id.json" \
        "{\"id\": \"$_id\", \"created\": \"$(date -u +%Y-%m-%dT%H:%M:%SZ)\", \"args\": {$_args}}" \
        || say "could not write notice $_id"
}
notice_clear() { for _id in "$@"; do rm -f "${NOTICES:?}/${_id:?}.json"; done; }

# nice_date DATE: "3 December 2026"
nice_date() { LC_ALL=C date -d "$1" '+%-d %B %Y' 2>/dev/null; }

# The date of an undo copy from its name (update-20261203-101500, in UTC).
copy_time() {
    printf '%s\n' "$1" | sed -n \
        's/^[a-z]*-\([0-9]\{4\}\)\([0-9][0-9]\)\([0-9][0-9]\)-\([0-9][0-9]\)\([0-9][0-9]\)\([0-9][0-9]\)$/\1-\2-\3T\4:\5:\6Z/p'
}

# ---- Packages ----------------------------------------------------------------------------
# The prepared updates in FILE, one per line: NAME VERSION ARCH
prepared_ids() {
    [ -r "$1" ] || return 0
    sed -n 's/^prepared_ids=//p' "$1" | tr ',' '\n' | awk -F';' 'NF >= 3 && $1 != "" {print $1, $2, $3}'
}

# Those of them that aren't installed (yet).
prepared_missing() {
    prepared_ids "$1" | while read -r _name _version _arch; do
        _have=$(dpkg-query -W -f '${db:Status-Abbrev}|${Version}' "$_name$(arch_suffix "$_arch")" 2>/dev/null) || _have=""
        case $_have in
            ?i*) dpkg --compare-versions "${_have#*|}" ge "$_version" || echo "$_name $_version $_arch" ;;
            *)   echo "$_name $_version $_arch" ;;
        esac
    done
}
arch_suffix() { case $1 in all|'') ;; *) echo ":$1" ;; esac; }

# The downloaded file of a package: NAME VERSION ARCH
cached_deb() { echo "/var/cache/apt/archives/$1_$(printf '%s' "$2" | sed 's/:/%3a/g')_$3.deb"; }

# Was dpkg itself cut off? (The test apt uses.)
dpkg_cut_off() {
    for _f in /var/lib/dpkg/updates/*; do
        case ${_f##*/} in *[!0-9]*) ;; *) return 0 ;; esac
    done
    return 1
}
dpkg_clean() { ! dpkg_cut_off && [ -z "$(dpkg --audit 2>&1)" ]; }

# Did PackageKit's last installation at start-up fail (or never finish)?
results_bad() { [ -e "$RESULTS" ] && ! grep -q '^Success=true' "$RESULTS"; }

# Back to dpkg's normal, careful way of writing.
fast_off() {
    [ -e "$FAST" ] || [ -e "$FAST_CONF" ] || [ -e "$CHECK_LIST" ] || return 0
    sync
    rm -f "${FAST_CONF:?}" "${FAST:?}" "${CHECK_LIST:?}"
}

# ---- Kernels --------------------------------------------------------------------------------
# Installed kernels, one per line: RELEASE VERSION   (6.12.57+deb13-amd64 6.12.57-1)
kernels() {
    dpkg-query -W -f '${db:Status-Abbrev}|${Package}|${Version}\n' \
        'linux-image-[0-9]*' 'linux-binary-[0-9]*' 2>/dev/null |
        awk -F'|' '$1 ~ /^.i/ && $2 !~ /-(dbg|unsigned)$/ {
            sub(/^linux-(image|binary)-/, "", $2); if (!seen[$2]++) print $2, $3 }'
}
# The kernel the start-up menu starts by default.
newest_kernel() {
    for _k in /boot/vmlinuz-*; do
        _k=${_k#/boot/vmlinuz-}
        [ ! -e "/boot/vmlinuz-$_k" ] || [ ! -e "/boot/initrd.img-$_k" ] || echo "$_k"
    done | sort -V | tail -n 1
}
# The last one that started properly (written by flint-boot).
kernel_ok() { cat /var/lib/flint/kernel-ok 2>/dev/null || :; }

# Is there a new start-up version that has not had one good, full start yet?
start_pending() {
    [ ! -e "$NEED_START" ] || return 0
    _new=$(newest_kernel) _ok=$(kernel_ok)
    [ -n "$_new" ] && [ "$_new" != "$_ok" ] || return 1
    # (No record at all: then the one that is running will do.)
    [ -n "$_ok" ] || [ "$_new" != "$(uname -r)" ]
}

# A fingerprint of everything that decides how Flint starts.
boot_fingerprint() {
    {
        find /boot -xdev -type f ! -name grubenv ! -name 'grub.cfg*' -printf '%P %s %T@\n' 2>/dev/null | sort
        dpkg-query -W shim-signed grub-efi-amd64-signed grub-pc-bin 2>/dev/null
    } | sha256sum
}
# The installed version of the running kernel's package ("" if there is none).
running_kernel_version() { kernels | awk -v r="$(uname -r)" '$1 == r {print $2}'; }

# ---- Space -----------------------------------------------------------------------------------
free_bytes() {
    _free=$(LC_ALL=C btrfs filesystem usage -b / 2>/dev/null | awk '/Free \(estimated\)/ {print $3; exit}')
    case $_free in
        ''|*[!0-9]*) _free=$(df -B1 --output=avail / | tail -n 1 | tr -d ' ') ;;
    esac
    echo "$_free"
}
