#!/bin/bash
# Test helper that runs INSIDE a Flint test VM, as root (test tool, not part
# of the package). It fetches jobs from serve.py on the host and sends back
# their output, so tests can run without typing into the VM. It talks HTTP
# with bash's built-in /dev/tcp, because the image has no curl or wget.
#
# First run (typed once into a terminal in the VM):
#   exec 3<>/dev/tcp/10.0.2.2/47613; printf 'GET /f/guest-agent.sh HTTP/1.0\r\n\r\n' >&3; sed '1,/^\r$/d' <&3 > a; sudo bash a
# installs itself as a service that starts on every boot.
# Jobs can download more files with:  flint-test-agent get /f/NAME FILE
HOST=10.0.2.2 PORT=47613

# get PATH FILE: download http://HOST:PORT/PATH into FILE.
get() {
    exec 3<>"/dev/tcp/$HOST/$PORT" || return 1
    printf 'GET %s HTTP/1.0\r\n\r\n' "$1" >&3
    local proto status line
    read -r proto status line <&3
    # Skip the headers (up to the empty line). bash's "read" takes one byte
    # at a time here, so "cat" gets exactly the body that follows.
    while IFS= read -r line <&3 && [ "$line" != $'\r' ]; do :; done
    if [ "$status" = 200 ]; then cat <&3 > "$2"; fi
    exec 3<&-
    [ "$status" = 200 ]
}

# put PATH FILE: upload FILE to http://HOST:PORT/PATH.
put() {
    # (Copied first: files in /proc report a size of 0.)
    cat "$2" > /run/put.tmp
    exec 3<>"/dev/tcp/$HOST/$PORT" || return 1
    printf 'PUT %s HTTP/1.0\r\nContent-Length: %d\r\n\r\n' "$1" "$(stat -c %s /run/put.tmp)" >&3
    cat /run/put.tmp >&3
    cat <&3 > /dev/null
    exec 3<&-
}

case "$1" in
    get) get "$2" "$3"; exit ;;
    run) ;;
    *)
        get /f/guest-agent.sh /usr/local/sbin/flint-test-agent || exit 1
        chmod 755 /usr/local/sbin/flint-test-agent
        cat > /etc/systemd/system/flint-test-agent.service <<UNIT
[Unit]
Description=flint-unplugd test agent (test VMs only)
After=network-online.target
Wants=network-online.target
[Service]
ExecStart=/usr/local/sbin/flint-test-agent run
Restart=always
[Install]
WantedBy=multi-user.target
UNIT
        systemctl daemon-reload
        systemctl enable --now flint-test-agent.service
        exit 0
        ;;
esac

put /r/hello /proc/sys/kernel/random/boot_id
while :; do
    if get /next /run/job.sh 2>/dev/null; then
        bash /run/job.sh > /run/job.out 2>&1
        put /r/job.out /run/job.out
    fi
    sleep 1
done
