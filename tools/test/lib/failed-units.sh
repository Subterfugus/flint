# failed_units: the system services that failed, one name per line, without one
# known crash. Sourced by check 20; checks 49 and 56 send it into their VMs.
#
# The known one: Debian's plymouthd (the start-up picture, 24.004.60-5) crashes by
# itself in some starts, with signal 11 or 6, after the picture has done its work.
# It did so in 14 of 90 starts of an image that had none of Flint's start-up,
# password or backup code yet (tools/exp/session-flake/RESULTS.md, section 2), and
# again on a release image on 2026-12-12 (tools/test/INTEGRATION-LOG-final.md). The
# desktop comes as usual, because SDDM waits for the picture to end, and Flint's
# own "this start was good" (boot-ok) doesn't look at it. plymouth-start failing in
# any other way still counts.
failed_units() {
    local unit facts
    for unit in $(systemctl --failed --no-legend --plain | awk '{print $1}'); do
        if [ "$unit" = plymouth-start.service ]; then
            facts="$(systemctl show -P Result "$unit") $(systemctl show -P ExecMainStatus "$unit")"
            case "$facts" in
                "core-dump 11"|"core-dump 6")
                    echo "(not counted: plymouthd's known crash, signal ${facts#* })" >&2
                    continue ;;
            esac
        fi
        echo "$unit"
    done
}
