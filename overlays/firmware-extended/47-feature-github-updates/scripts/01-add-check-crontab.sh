#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

if [[ -z "$CREATE_FIRMWARE" ]]; then
  echo "Error: This script should be run within the create_firmware.sh environment."
  exit 1
fi

set -eo pipefail

# Stock firmware or 42-feature-https provides crond and this file
CRONTAB="$ROOTFS_DIR/etc/crontabs/root"
if [[ ! -f "$CRONTAB" ]]; then
  echo "ERROR: no root crontab, firmware updates would not be checked"
  exit 1
fi

echo ">> Adding firmware update check to root crontab..."
[[ -s "$CRONTAB" && -n "$(tail -c1 "$CRONTAB")" ]] && echo >> "$CRONTAB"
# Hourly, and the helper decides whether a check is due: a fixed time of day
# would be missed by a printer that is off then
echo "23 * * * * /usr/local/sbin/github-update scheduled" >> "$CRONTAB"
