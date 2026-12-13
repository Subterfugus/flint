# flint-privacy: how to check it works

Run these on a booted stick or VM, in Konsole. **None of this has been run
yet**: everything was written from the upstream documentation for Debian 13
(NetworkManager 1.52, systemd 257, firewalld 2.x, Avahi 0.8, Plasma 6.3).
`<dev>` means the Wi-Fi or Ethernet device name (`nmcli device` lists them).
Items marked **must pass before v1** are the ones that could cause a "why
doesn't this work?" moment.

## Nothing listens on the network

| Check | Expected |
|---|---|
| `sudo ss -tulpn` | Only `127.0.0.x`/`::1` listeners, plus `avahi-daemon` on UDP 5353 and NetworkManager's DHCP client. No `kdeconnectd` (1714-1764), nothing on 5355 (LLMNR), no `exim4` |
| `apt-cache policy kdeconnect cups-browsed exim4-daemon-light` | `Candidate: (none)` for each |
| `systemctl is-enabled openvpn.service` | `disabled` |
| `systemctl is-enabled ModemManager.service` | `enabled` (kept for USB mobile broadband) |

## Identity on each network

| Check | Expected |
|---|---|
| `ip link show <dev>` while connected | the address differs from `permaddr`; it's the same after reconnecting to the same network and different on another network |
| `ip link show <wifi>` while scanning (`nmcli device wifi rescan`) | a random address |
| `sudo tcpdump -i <dev> -vv port 67 or port 68` while connecting | no `Hostname` option; the `Client-ID` differs between two networks |
| `sudo tcpdump -i <dev> -vv port 546 or port 547` on an IPv6 network with DHCPv6 | the client DUID differs between two networks |
| `ip -6 addr show <dev>` | an address marked `temporary` |
| `resolvectl status` | `-LLMNR -mDNS` on every link; the network's own DNS server on the Wi-Fi link; no Global DNS servers |
| **must pass before v1:** iPhone USB tethering, Android USB tethering | both connect (they keep their own address; see `[connection-flint-usb-tethering]`) |

## Firewall

| Check | Expected |
|---|---|
| `sudo firewall-cmd --get-default-zone` / `--list-all` | `public`; `services: dhcpv6-client mdns` |
| From a second VM on the same network: `nmap -sU -sT -p 1-2000,5353,5355 <stick IP>` | everything closed or filtered except UDP 5353 |
| **must pass before v1:** network printer on Wi-Fi | listed in LibreOffice → Print and in Settings → Printers → Add printer |
| **must pass before v1:** eSCL network scanner | found by Skanlite |
| **must pass before v1:** Chromecast | Brave's menu → Cast… lists it |
| **must pass before v1:** Proton VPN with IPv6 | connects; https://test-ipv6.com shows IPv6 working (or cleanly "no IPv6"), and the kill switch still blocks traffic when the VPN is cut |
| Wi-Fi hotspot (Settings → Wi-Fi → Hotspot) | a phone can join and browse (NetworkManager should put it in firewalld's `nm-shared` zone) |

## Printing without auto-added printers

| Check | Expected |
|---|---|
| Join a network with several printers, wait 2 min, `lpstat -v` | empty (nothing was added by itself) |
| **must pass before v1:** plug in a USB printer made in the last ~8 years | it appears in the print dialog and in Settings → Printers |
| On a second computer: `avahi-browse -art` and `avahi-resolve -n flint.local` | nothing from this stick, not even its name (`avahi-listen-only.nft`) |
| `lpadmin -p x -E -v socket://127.0.0.1:9 -m raw` as the person | asks for the password; Settings → Printers → Add printer asks once, too |
| `systemctl is-active cups.service` two minutes after signing in, no printer used | `inactive` (it stays up after a job has been printed, until the next start) |

## DNS

| Check | Expected |
|---|---|
| `brave://policy` | `DnsOverHttpsMode` = automatic and `DnsOverHttpsTemplates` = Quad9, status OK |
| https://on.quad9.net in Brave (Proton VPN off) | "YES, you are using Quad9" |
| **must pass before v1:** a real hotel/café sign-in page | Plasma shows "Sign in to network" by itself, the page opens, and after signing in websites load |
| `nmcli networking connectivity check` | `full` on a normal network, `portal` behind a sign-in page |
| **must pass before v1:** home router page by name (e.g. `http://fritz.box`) and a NAS/printer by name in Brave | opens (Brave should fall back to the network's DNS for names Quad9 doesn't know) |
| Proton VPN on: `resolvectl status` | the VPN link has `DNS Domain: ~.` and Proton's DNS server; nothing else would get lookups |

## Clock

| Check | Expected |
|---|---|
| `timedatectl` | `System clock synchronized: yes`, `NTP service: active` |
| `timedatectl timesync-status` | a `debian.pool.ntp.org` server |

## Logs, crashes, feedback

| Check | Expected |
|---|---|
| `journalctl --disk-usage` | under 50M |
| `journalctl -b -u NetworkManager -u wpa_supplicant -u avahi-daemon` after joining a network | no lines naming the network or access point (warnings/errors only) |
| `kill -SEGV $(pidof kwrite)`, then `coredumpctl list` | the crash is listed, COREFILE `none`; `/var/lib/systemd/coredump/` empty |
| `systemctl --user status drkonqi-sentry-postman.timer` | `masked` |
| `ls ~/.cache/drkonqi/sentry-envelopes/` after that crash | empty or missing |
| System Settings → User Feedback | Plasma: Disabled |
| `cat /etc/mailname` | `flint`, or no such file |
