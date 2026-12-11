#!/bin/bash
# Turn on the services a desktop needs and boot straight into the graphical login.
set -euo pipefail

systemctl enable NetworkManager.service
systemctl enable systemd-resolved.service
systemctl enable sddm.service
systemctl set-default graphical.target
