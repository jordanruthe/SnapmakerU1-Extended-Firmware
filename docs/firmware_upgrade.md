---
title: Firmware Upgrade Channels
---

# Firmware Upgrade Channels

Controls how the stock `unisrv` firmware-update check behaves. Configure the channel via **Integrations → Firmware Upgrade** in Firmware Config, or via the
`components.upgrade` setting in `extended/extended2.cfg`.

Stock firmware periodically asks `https://id.snapmaker.com/api/device/firmware/latest`
whether a new build is available. This project can redirect that check to a
community-run mirror, or disable it outright.

> **Note:** This only has an effect if the printer is connected to Snapmaker
> Cloud. `unisrv` only performs the firmware-update check while signed in, so
> `components.upgrade` is a no-op on a printer that doesn't use Snapmaker Cloud.

## Channels

```ini
[components]
upgrade: none   # or: stable, testing, develop
```

- **none** (default) — the update check fails immediately without making
  any network request at all, so the device never contacts any update host.
- **stable** — redirects the check to a Cloudflare Pages mirror tracking the
  latest tagged [GitHub release](https://github.com/paxx12/SnapmakerU1/releases)
  of this project.
- **testing** — same mirror, but tracks whichever of a release or pre-release
  is newest.
- **develop** — same mirror, but tracks the latest build off the `develop`
  branch — whatever is queued for the next release, ahead of any tag.

## Upstream builds only

Upgrades are only available on release builds of
[`paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware`](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware).
Each image stores one mirror endpoint in `/etc/FIRMWARE_UPGRADE_URL` and asks
it for every channel. The release workflow that builds the image sets it from a
repository variable:

| Build | Repository variable |
|-------|---------------------|
| release (`pre_release.yaml`) | `FIRMWARE_UPGRADE_URL` |
| rolling `develop` (`develop.yaml`) | `FIRMWARE_UPGRADE_DEVELOP_URL` |

An image without `/etc/FIRMWARE_UPGRADE_URL` (a fork's release, a pull request build or a local
`make build`) has no upgrades: the setting and the quick actions are hidden,
and the update check stays blocked as if `none` were selected.

To test upgrades in a local build, set `FIRMWARE_UPGRADE_URL`:

```bash
FIRMWARE_UPGRADE_URL=https://snapmakeru1-extended-firmware.pages.dev/api/device/firmware/latest \
  ./dev.sh make build PROFILE=extended OUTPUT_FILE=firmware/U1_extended.bin
```

If the mirror is asked about a build profile it never publishes, it returns an
error. It can be configured to answer that the printer is already up to date
instead.

## What is being sent

When `stable`, `testing`, or `develop` is selected, `unisrv`'s update-check
request is rewritten to the mirror with the following query parameters:

| Parameter | Source | Example |
|-----------|--------|---------|
| `channel` | the selected value (`stable`/`testing`/`develop`) | `stable` |
| `version` | `/etc/VERSION` — stock firmware version | `1.5.1` |
| `build_version` | `/etc/BUILD_VERSION` — this project's `git describe` string | `0.9.0-paxx12-1-gabcdef0` |
| `build_profile` | `/etc/BUILD_PROFILE` — the build profile used | `extended` |

The updater always keeps the current build profile when selecting a firmware
asset. If the selected channel has no image for that profile, it falls back to
the next less-stable channel that has one, in the order `stable` → `testing` →
`develop`. For example, the rolling `extended-multiace` and `extended-afc`
profiles are only published on `develop`, so a printer running one of them is
offered the `develop` build even on `stable` or `testing`. "Check for Firmware
Upgrade" prints a note when this happens. Once a profile is published on the
selected channel, that channel's build is offered again.

The device's own `Authorization: Bearer` token is stripped before the
request is sent, so no Snapmaker account credentials reach the mirror.
Nothing else from the request is forwarded — no printer serial number,
network info, or usage data.

When `none` is selected, no request is made at all: the check is failed
locally before any network I/O happens.

See [`overlays/firmware-extended/40-feature-upgrade-firmware`](https://github.com/paxx12/SnapmakerU1/tree/main/overlays/firmware-extended/40-feature-upgrade-firmware)
for the implementation.

## GitHub update checks

Builds that follow a GitHub release, such as the `rolling-custom` builds of a
fork, check that release for a newer build. Nothing is installed automatically.

The first build with this feature has to be installed by hand, for example
with **Firmware Upgrade (Upload)** in Firmware Config. An image checks only when
it contains these files, written at build time:

| File | Content |
|------|---------|
| `/etc/FIRMWARE_SOURCE_URL` | the repository, from `FIRMWARE_SOURCE_URL` |
| `/etc/FIRMWARE_RELEASE_TAG` | the release tag, from `FIRMWARE_RELEASE_TAG` |
| `/etc/FIRMWARE_BUILD_TIME` | when the image was built |

`develop_custom.yaml` sets both variables, so a fork's builds follow the fork.

- **Check for Updates** checks now and shows the version, date, size and recent
  changes. When there is an update, **Install Firmware Upgrade** appears.
- **Integrations → Automatic Update Check** sets the schedule: daily (default),
  every 6 hours or disabled. The `extended2.cfg` setting is:

  ```ini
  [updates]
  github_check: daily   # or: 6h, disabled
  ```

  A check also runs about two minutes after boot unless disabled. A failed
  check is tried again within an hour.
- The **Firmware Updates** status shows the installed build, the last check and
  whether an update is available.
- When a scheduled check first finds a version, the
  [Apprise notifiers](notifications.md#apprise-notifiers) get one message.

The release asset must be named `U1_<profile>_<version>_upgrade.bin` for the
installed profile and have a SHA256 digest. A build made after the release
asset was uploaded is reported as newer, not as an update.

**Install Firmware Upgrade** refuses while a print is running or paused. If
Klipper does not answer, it warns and continues.

### What is sent to GitHub

One `GET https://api.github.com/repos/<owner>/<repo>/releases/tags/<tag>` per
check, with the `User-Agent` `u1-firmware-update-check` and no token. GitHub
sees the printer's public IP address. The installed version, profile and serial
number are not sent. Downloading an update fetches the asset from GitHub.

## MCU Firmware

Stock firmware flashes the main MCU and every print head MCU on each
upgrade. Extended firmware skips any MCU that already runs the MCU firmware
in the upgrade file, which makes upgrades between builds of the same stock
version noticeably faster. MCUs that differ are flashed as before.

The upgrade is performed by the firmware being upgraded from, so the skip
applies starting with the upgrade after the first one to an Extended build
that includes it.

See [`overlays/firmware-extended/45-feature-skip-current-mcu`](https://github.com/paxx12/SnapmakerU1/tree/main/overlays/firmware-extended/45-feature-skip-current-mcu)
for the implementation.
