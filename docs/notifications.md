---
title: Push Notifications
---

# Push Notifications

Print, progress, error and filament notifications with camera snapshots,
sent through ntfy, Pushover, Gotify, Telegram, Discord, email or a webhook.
Every notification's text and picture can be edited, and you can add your
own.

<img src="screenshots/pushraker-ntfy-complete.png" width="330" alt="Print complete in the ntfy app, with the snapshot taken before the printer parks">

*Print complete notification*

[pushraker](https://github.com/noon92/pushraker) is built into the
firmware, but nothing is sent until you set it up: open **Push
Notifications** from the Links list at the top of
[Firmware Config](firmware_config.md) (`http://<printer>/notifications/`).
With [Ask AI](ai_assistant.md) on, you can also ask it to set them up and send
a test notification. It asks for the service's details and you confirm each
change. It never sees stored tokens again.

<img src="screenshots/pushraker-editor.png" alt="The editor for Print started: title, contents, the values they can use, the image, and a preview">

*Notification template editor*

<img src="screenshots/pushraker-email.png" width="600" alt="Not enough filament by email, with the spools and the order the printer would use them">

*Not enough filament by email*

## Apprise notifiers

[Firmware Config](firmware_config.md) can also add a Moonraker
[notifier](https://moonraker.readthedocs.io/en/latest/configuration/#notifier)
for any service
[Apprise supports](https://appriseit.com/services/), without
editing config files.

Use Push Notifications (above) if it handles your service: it has camera
snapshots, progress and filament notifications and editable templates. Use an
Apprise notifier for other services, such as Slack, Matrix or Teams. It sends a
line of text for print events. If you set up both for the same service, you get
both messages.

Open Firmware Config, then **Apprise Notifiers** under **Notifications**:

- **Add or replace a notifier** asks for a name, an Apprise URL and the events.
  The events are `started`, `paused`, `resumed`, `complete`, `error`,
  `cancelled` or `*` for all of them. Left empty, you get `complete`, `error`,
  `cancelled` and `paused`
- **Remove a notifier** asks for the name
- **Send Test Notification**, under the **Notifications** actions, sends a test
  to every notifier added here and reports why one failed

Adding and removing restart Moonraker, which does not stop a running print.
After adding, a test is sent. If it fails, for example because the printer is
offline, the notifier stays saved.

A Klipper macro can send its own message through a notifier:

```
{action_call_remote_method("notify", name="phone", message="Filament changed")}
```

Services that act on the printer itself, such as `syslog://` and `dbus://`,
and URL parameters that read local files, such as `template=` for Discord and
Slack or `keyfile=`, are refused.

### Where the URL is stored

The notifiers are in `extended/moonraker/06_apprise_notifiers.cfg`. Notifiers
you write by hand in other files are left alone and are not listed or tested
here.

The URL usually contains a password or token. It is written with every
character escaped, so it is not readable at a glance, including in
`moonraker.log` and `/server/notifiers/list`. This is not encryption: anyone who
has the file, the log or access to the web interface can decode it.
[Config backups](firmware_config.md) include the file, with the credentials.

## Known issues

1. Bug (up to `pushraker` 0.4.7): If email is enabled as the only notification destination, the settings UI refuses to save.  
   Workaround: Enable push notifications under `Push`, add a fictitious `ntfy` server, such as `https://example.invalid` or simply click `Use public server`, then disable push notifications and click save. No notification will be sent via ntfy (confirmed via logs).

## pushraker Documentation

- [Setup](https://github.com/noon92/pushraker/blob/main/docs/guide.md#setup)
- [Choosing a service](https://github.com/noon92/pushraker/blob/main/docs/guide.md#choosing-a-service)
- [Editing notifications](https://github.com/noon92/pushraker/blob/main/docs/guide.md#templates)
- [Custom notifications](https://github.com/noon92/pushraker/blob/main/docs/guide.md#custom-notifications)
- [Troubleshooting](https://github.com/noon92/pushraker/blob/main/docs/guide.md#troubleshooting)
- [Full guide](https://github.com/noon92/pushraker/blob/main/docs/guide.md)

Questions and ideas: the
[pushraker channel](https://discord.com/channels/1086575708903571536/1561488591228510308)
on the Snapmaker Discord.
