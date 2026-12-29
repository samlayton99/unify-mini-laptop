# Unify Mini + Laptop

Start work on your Mac mini, close your laptop, and come back to the same session. From the laptop you can also send a file, check an agent's progress, or schedule a task for tomorrow morning.

The mini does the work. The laptop is a window into it. You can use **Unify.command** from Finder, speak to a trusted local agent, or use the short Terminal commands below.

## Start here

**On each Mac**, download the same release using **Code → Download ZIP**, expand it, and move the folder to a permanent local location outside Desktop, Documents and cloud storage. Start with the mini. Keep it plugged in, awake and signed in. Locking the screen is fine.

1. **Prepare access.** Use [the pairing checklist](docs/private-configuration.md). You need Python 3.9 or newer on both Macs, tmux on the mini, and a verified private login from the laptop. The installer can install tmux through Homebrew with permission.
2. **On the mini**, double-click **Unify.command** and choose `mini`. Leave the return connection blank if you only want to initiate connections from the laptop.
3. **On the laptop**, double-click **Unify.command** and choose `laptop`. Enter your verified connection name at the local prompt. You can enable the 15-minute settings timer now or later.
4. **Try it.** Choose **Check both Macs**, then **Open terminal**. Start a task. Press Control-B, release, then D to detach. Open the terminal again to reconnect.

If macOS blocks the downloaded launcher, review the source and follow your organization's software policy. Do not bypass security warnings. From Terminal, the equivalent setup commands in the reviewed folder are `./bootstrap.sh mini` and `./bootstrap.sh laptop`.

[Everyday guide](docs/guide.html) · [Agent instructions](AGENTS.md) · [Private settings and recovery](docs/private-configuration.md) · [Security](SECURITY.md)

## The commands

The setup offers to add these commands to new Terminal windows. You can also run each directly from `utilities/` in the checkout.

| I want to… | Command on the laptop |
|---|---|
| Resume my main terminal | `home` |
| Open a separate session for a project | `home planning` |
| See the mini's desktop | `screen-home` |
| Send a file or folder to the mini's Downloads | `send "Meeting notes.pdf"` |
| Retrieve a file from the mini's Downloads | `send --get "Brief.md"` |
| Copy my clipboard to the mini | `clip` |
| Check resources and connection | `fleet` |
| Open the folder for selected shared preferences | `setup-update --folder` |
| Open a website in the mini's browser | `browse example.org` |

Use `send` and `clip` deliberately. The recipient must have the right access to Downloads or a signed-in desktop. A received item never replaces an existing local item. For a return transfer you can always initiate `send --get` from the laptop.

## Try a background job

This example needs no AI account and performs no external actions.

```sh
runon -- /bin/date
runon status
runon tail
```

The mini owns the job even after you disconnect. Press Control-C to stop watching the log. Use the ID printed by the first command with `runon logs ID` to read the last 100 lines later.

To test a morning schedule, save a harmless clock check on the mini. Times use the mini's local clock.

```sh
runon deploy morning --daily 08:00 -- /bin/date
runon start morning
runon list
runon pause morning
```

Use `runon resume morning` when you want it to run daily. For a recurring interval, replace `--daily 08:00` with `--every 60`. Pause skips future automatic starts. It does not cancel a running task. See [running agents](docs/agents.md) for a workflow that produces a useful brief.

## Use your preferred agent

- **Interactive terminal tools** — type `home`, start your usual tool on the mini and reconnect later. Sign in on the mini itself.
- **Desktop apps** — use Screen Sharing to work in the copy running on the mini. A task started in a laptop-only app does not migrate when the lid closes.
- **Clients that support local MCP servers** — run `agent-bridge --config` for the local configuration. The optional bridge can report health, list job summaries and request a run of a specifically approved task. It cannot deploy arbitrary commands or read files and logs.
- **Scheduled agents** — use a trusted, noninteractive command with `runon deploy`. An interactive app with a login prompt needs an attended session.

There is no shared cloud account, public web endpoint or additional always-on server in this project. Existing Mac login access is powerful. Use a dedicated standard account for work automation and follow company data policies.

## What stays in sync

| Item | Behavior |
|---|---|
| Open terminal, agent processes, active working files | Live on the mini. Reconnect instead of reconciling two copies. |
| Selected settings and agent preferences | Use the dedicated preferences folder on each Mac. Run `setup-update` now, or `setup-update --enable` for login and 15-minute checks from the laptop. |
| Documents and supported Apple apps | Use [iCloud Drive](https://support.apple.com/guide/icloud/set-up-icloud-drive-mm203b05aec8/icloud) and the apps' native sync if your policy permits. Never put the checkout or its private folder in cloud storage. |
| Other files and clipboard | Explicit handoffs only. |
| Credentials, native connection details, app logins and chats | Stay under each provider's local access controls. This project does not replicate them. |

The mini must remain powered, awake and reachable. Closing the laptop is supported. A mini reboot ends live terminal sessions. Scheduled tasks can run again after the user logs in. A sleeping laptop cannot initiate settings sync until it wakes. Keep an independent backup of important work.
