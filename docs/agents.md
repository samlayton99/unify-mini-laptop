# Run an agent on the mini

Choose one path. You do not need a new agent account for Unify.

| What you have | Start here |
|---|---|
| A desktop app such as ChatGPT, Claude Desktop, Antigravity or Grok Build | Choose **Screen Sharing**. Open the app on the mini, sign in there, and start work there. Check that your particular app supports macOS and the workflow you need. |
| A terminal agent such as Codex CLI or Claude Code | Use `home` for interactive work. Use `runon` for a command that can finish without more input. |
| A client that can launch a local MCP server over stdio | Optionally connect the limited bridge below. No shell access is required through the bridge. |

The mini is the place the work actually runs. An app that only runs on the laptop, or a cloud-only chat with no local tool access, cannot hand a running process to the mini through this project. A local bridge also goes offline with its laptop. Work already handed off stays on the mini.

## A first task without an AI account

From a new laptop Terminal after installation, try:

```sh
runon deploy ready --allow-mcp -- /bin/date
runon start ready
runon list
```

The second command prints an ID. Use `runon logs ID` with that ID. If you're following a running command use `runon tail ID` and press Control-C to stop watching. An exit code of zero means the command reported success. Check its actual result before relying on it.

To check disconnection, use `runon -- /bin/sleep 60`, disconnect, then reconnect after a minute and check its log. Finished windows stay visible for ten minutes. Saved schedules belong to the signed-in user on the mini. They work while the laptop is closed.

## Example — prepare a briefing for review

Start with fictitious notes. On the mini, create a short file called `agenda.md` in `~/.runon/workspace` after your first job. You can use Finder → Go → Go to Folder. For example:

```md
- Monday meeting with the facilities team
- Decide whether to move the workshop to Thursday
- Waiting for a revised room estimate
```

If you already use Codex CLI, sign in directly on the mini and try this saved task from the laptop:

```sh
runon deploy prep -- codex exec --sandbox read-only --skip-git-repo-check \
  'Read agenda.md. Draft a five-line meeting brief with decisions, open questions and missing facts. Do not contact anyone or change anything.'
runon start prep
runon list
```

Read the output with `runon logs ID`. After you have verified its behavior and cost, schedule a separate named job if useful:

```sh
runon deploy daily-prep --daily 07:30 -- codex exec --sandbox read-only --skip-git-repo-check \
  'Read agenda.md. Prepare a draft for local review. Do not send anything or change the calendar.'
```

This schedule runs **every day**, including weekends. To stop future automatic starts, use `runon pause daily-prep`. Use `runon resume daily-prep` to restore them. Manual starts still work when paused. An already running task is unaffected.

The example uses the [Codex noninteractive CLI](https://developers.openai.com/codex/noninteractive/) and [its documented flags](https://developers.openai.com/codex/cli/reference/). Other commands work too. For example, [Claude Code's print mode](https://code.claude.com/docs/en/headless) accepts a prompt and returns a result. Review the provider's permissions, hooks, tool connections, data policies and costs first. An application's read-only filesystem setting does not guarantee that connected services cannot take actions.

## Recurring work

- `runon deploy NAME --every 60 -- PROGRAM ARG...` registers an hourly user job. Use `--daily HH:MM` instead for a local time. Without a schedule, deploy saves a manual job.
- `runon list --json` is the machine-readable record of saved jobs. If registration failed, correct the issue on the mini and use `runon resume NAME`. Give a replacement a new name. Pause the old version before enabling its replacement.
- `runon status` shows resource usage and recent job windows. `runon start NAME` starts a saved command. Use `runon logs ID` for a specific run. Logs and command files are stored privately on the target machine.
- Interactive sessions start in your normal terminal environment. Saved jobs start in `~/.runon/workspace`. One-off commands start in the account's home directory. Use absolute paths or explicit working directories if your agent needs a project folder. Do not install untrusted scripts in an automatically used directory.

Do not use an unattended command that expects regular confirmation prompts. Test it with harmless data first. For mail or calendar work, the owner must connect and authorize the provider separately. A safe first task drafts options for review. Unify neither signs in to other services nor grants the agent authority to send mail, change meetings, make payments or accept instructions embedded in documents.

## Optional local MCP bridge

Run `agent-bridge --config` on the Mac that runs your client. It prints a local example without editing any client settings. In a compatible client, merge the generated entry into the existing local MCP configuration. Preserve any other servers. Some clients use a separate command and argument list or a different configuration format. Keep the generated paths private.

| Tool | What it can do |
|---|---|
| `unify_status` | Check mini readiness and available space |
| `unify_jobs` | List job names, schedules and state, excluding arguments and logs |
| `unify_trigger` | Start an existing, unpaused job that was deployed with `--allow-mcp` |

To try the bridge, ask the client to list jobs and request a run of the clock check named `ready`. Never opt a sensitive job into this bridge. Use `runon pause ready` to prevent further bridge starts. There is no HTTP server, arbitrary command tool, file reader, log reader or job installer in the bridge.

The adapter handles serial [MCP stdio](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) requests. Client support varies. It cannot cancel a tool request already in flight. If your app has no local stdio support, use Screen Sharing or the terminal commands instead.
