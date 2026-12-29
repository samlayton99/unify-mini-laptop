# Pairing and recovery

## Before the first connection

1. Use a trusted local network or a private network approved by your organization. Keep both Macs updated. Use a **standard account** on the mini. For a work device, ask your IT administrator before enabling remote access or connecting personal cloud accounts.
2. On the mini, open System Settings → General → Sharing. Follow [Apple's Remote Login guide](https://support.apple.com/guide/mac-help/allow-a-remote-computer-to-access-your-mac-mchlp1066/mac). Limit access to the intended account. Leave broad disk access off.
3. Have the owner or administrator establish key-based access using the native client. Verify the mini's identity through a trusted independent channel before accepting it. Store access information only on the two devices. Keep private keys on the originating machine. If unattended access relies on a local key agent, confirm it works after login. Setup needs an existing connection name that works without a password prompt. It never accepts a new host identity automatically.
4. For GUI work, optionally enable [Screen Sharing](https://support.apple.com/guide/mac-help/turn-screen-sharing-on-or-off-mh11848/mac) for the same limited account. To keep running with the screen off, check [Energy settings](https://support.apple.com/guide/mac-help/set-sleep-and-wake-settings-mchle41a6ccd/mac) on the mini. The display can sleep independently of the computer.
5. Use a maintained [Python 3 release](https://www.python.org/downloads/macos/) on each Mac. The scripts also run with the Python 3.9 interpreter included in some Apple developer tools. Install [tmux](https://github.com/tmux/tmux/wiki/Installing) on the mini. If Homebrew is already available, setup can install tmux with permission. No Python packages or cloud subscriptions are required.

For help from an agent, copy this request into an authorized local assistant:

> Read this checkout's AGENTS.md and pairing guide. Check each prerequisite without revealing machine details. Help me establish a verified private connection to my own mini. Use the existing setup commands. Never send credentials or open network access without my permission. Stop for sign-in or identity verification. Finish with a harmless background task and a status check.

## Install

Run **Unify.command** on the mini first and then on the laptop. The script asks for only the other Mac's local connection name. The mini can skip its return connection. From the laptop you can still work in either direction with `send` and `send --get`. Only set up the reverse direction if you need to initiate transfers from the mini itself.

The checkout must stay in place. The installer creates a per-user pointer at `~/.local/share/unify-mini-laptop/current` and stores local choices in ignored `.private/machine.conf`. It can add one line to your shell profile after saving the old file privately. Open a new Terminal window to use the commands. To skip the shell change, use the Finder menu or call the scripts in `utilities/` directly.

The [empty template](../templates/machine.conf.example) documents optional editor and Screen Sharing fields. Use a local editor for these. The loader accepts literal unquoted fields and never evaluates them. Keep `.private` at mode 700 and its files at 600. Use no passwords in addresses. Do not share generated configuration.

## Preferences

On either machine open `setup-update --folder`. Put a small, non-confidential text file there, such as `style.md` with your preferred language and date format. On the laptop run `setup-update`. To continue automatically, choose `setup-update --enable`. To stop, choose `setup-update --disable`.

Only the top level of the dedicated folder is eligible. Accepted extensions are `.md`, `.txt`, `.json`, `.toml`, `.yaml` and `.yml`. Use simple names beginning with a letter or digit. Maximums are 128 files, 64 KiB each and 1 MiB combined. Only UTF-8 text is supported. Hidden files, links and sensitive names are excluded. Native application settings, scripts, keys and password stores never belong here. Tell your agent which preferences to read.

A change on one side updates the other. If both versions changed, the sync stops before choosing a winner. Previous copies of updated files are kept in the private backups folder. Resolving a conflict means saving both versions privately and making the chosen contents identical on the two Macs before retrying. Removing a file on one Mac alone restores it from the other. For intentional retirement, pause the timer and move both copies elsewhere.

## Troubleshooting

| Symptom | What to check |
|---|---|
| Commands missing | Open a new terminal, or use the menu. Run `./utilities/smoke-test.sh` from the checkout. |
| Mini unavailable | Check power, login, private connectivity and identity verification. Never bypass the check. |
| Scheduling unavailable | Log in to the mini's desktop. Check that tmux and the agent executable are available. Use absolute executable paths for nonstandard installations. |
| File transfer refused | Check the destination Downloads folder, permissions, duplicate names, links and private material. Use a different name to keep both copies. |
| Settings blocked | Compare the two preferences folders privately. Repair the conflict and run `setup-update` again. |
| Desktop automation stops | The relevant app must be open on the mini. Some actions need an unlocked GUI or one-time owner approval. |

## Update or retire

Keep the checkout at its installed path. Review new releases before updating. In a Git clone, use a clean fast-forward after review. For a ZIP installation, keep the private folder and refresh the reviewed files in place. Rerun bootstrap on each Mac. It preserves local settings. Do not replace a private folder with a template.

To retire, disable settings sync, pause scheduled jobs and disconnect the local bridge in each client. Review saved schedules and unload only the corresponding user LaunchAgents. Keep private logs and settings until the owner decides what to retain. Remove the setup's single shell include and user pointer only after confirming their targets. Nothing here disables system services that you may use independently.
