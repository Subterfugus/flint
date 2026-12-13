# Shared by the update checks (55 to 57): a small app that can be updated.
#   . "$FLINT_REPO/tools/test/lib/test-update.sh"
#   test_update_setup      makes flint-update-test 1.0 and 2.0, offers both in
#                          a source of its own, installs 1.0, and puts 2.0
#                          among the downloads, like the App Store does
#   test_update_prepare    lists 2.0 as a prepared update (PackageKit's files)
#   test_update_version    the installed version ("" if none)
#   test_update_cleanup    takes everything away again
TU_REPO=/var/lib/flint-test-repo
TU_LIST=/etc/apt/sources.list.d/flint-test-repo.sources
TU_NAME=flint-update-test
TU_FILE=/usr/share/flint-update-test/data
TU_UPD=/var/lib/flint/updates
TU_PK=/var/lib/PackageKit

test_update_build() {       # VERSION
    local d=$TU_REPO/build-$1
    mkdir -p "$d/DEBIAN" "$d${TU_FILE%/*}" || return 1
    printf 'data of version %s\n' "$1" > "$d$TU_FILE"
    (cd "$d" && find usr -type f -exec md5sum {} +) > "$d/DEBIAN/md5sums"
    printf 'Package: %s\nVersion: %s\nArchitecture: all\nMaintainer: Flint <flint@localhost>\nInstalled-Size: 4\nDescription: test of updates\n' \
        "$TU_NAME" "$1" > "$d/DEBIAN/control"
    dpkg-deb --root-owner-group -b "$d" "$TU_REPO/${TU_NAME}_$1_all.deb" >/dev/null || return 1
    {
        cat "$d/DEBIAN/control"
        echo "Filename: ./${TU_NAME}_$1_all.deb"
        echo "Size: $(stat -c %s "$TU_REPO/${TU_NAME}_$1_all.deb")"
        echo "SHA256: $(sha256sum < "$TU_REPO/${TU_NAME}_$1_all.deb" | cut -d' ' -f1)"
        echo
    } >> "$TU_REPO/Packages"
}

test_update_setup() {
    mkdir -p "$TU_REPO" && : > "$TU_REPO/Packages" || return 1
    test_update_build 1.0 && test_update_build 2.0 || return 1
    printf 'Types: deb\nURIs: file:%s\nSuites: ./\nTrusted: yes\n' "$TU_REPO" > "$TU_LIST"
    apt-get update -q -o Dir::Etc::sourcelist="$TU_LIST" -o Dir::Etc::sourceparts=/dev/null \
        -o APT::Get::List-Cleanup=false || return 1
    dpkg -i "$TU_REPO/${TU_NAME}_1.0_all.deb" || return 1
    cp "$TU_REPO/${TU_NAME}_2.0_all.deb" /var/cache/apt/archives/
}

test_update_prepare() {
    # A running PackageKit forgets prepared updates a few seconds after the
    # installed programs changed, and test_update_setup has just done that.
    systemctl stop packagekit.service
    mkdir -p "$TU_PK"
    printf '[update]\nprepared_ids=%s;2.0;all;flint-test\n' "$TU_NAME" > "$TU_PK/prepared-update"
    printf 'reboot' > "$TU_PK/offline-update-action"
    rm -f /var/lib/PackageKit/offline-update-competed
    ln -sfn "$TU_PK/prepared-update" /system-update
}

test_update_version() { dpkg-query -W -f '${db:Status-Abbrev}|${Version}' "$TU_NAME" 2>/dev/null | sed -n 's/^ii *|//p'; }

test_update_cleanup() {
    dpkg --purge "$TU_NAME" >/dev/null 2>&1
    rm -rf /var/lib/flint-test-repo
    rm -f /etc/apt/sources.list.d/flint-test-repo.sources \
          /var/lib/apt/lists/_var_lib_flint-test-repo_* \
          /var/cache/apt/archives/flint-update-test_1.0_all.deb \
          /var/cache/apt/archives/flint-update-test_2.0_all.deb \
          /etc/apt/apt.conf.d/95flint-fast /etc/flint/test-battery /system-update
    rm -f /var/lib/PackageKit/prepared-update /var/lib/PackageKit/offline-update-action \
          /var/lib/PackageKit/offline-update-competed
    rm -f /var/lib/flint/updates/prepared-update /var/lib/flint/updates/after \
          /var/lib/flint/updates/rearm /var/lib/flint/updates/chosen /var/lib/flint/updates/dpkg-running \
          /var/lib/flint/updates/fast /var/lib/flint/updates/repair-online \
          /var/lib/flint/updates/check-list /var/lib/flint/updates/pending-copy
    rm -f /var/lib/flint/updates/notices/U-1.json /var/lib/flint/updates/notices/U-2.json \
          /var/lib/flint/updates/notices/U-3.json \
          /var/lib/flint/updates/notices/U-4.json /var/lib/flint/updates/notices/U-6.json \
          /var/lib/flint/updates/notices/U-8.json /var/lib/flint/updates/notices/U-19.json
    rm -f /run/flint/update-state /run/flint/no-undo-copy /run/flint/boot-before /run/flint/kernel-before
}
