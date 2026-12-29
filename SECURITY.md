# Trust and privacy

**Use this only with a Mac account you control and a private connection whose identity you have verified.** This is remote access with the privileges of the signed-in user. A separate standard account with access only to approved work is the safest starting point.

- The setup uses the operating system's existing authenticated transport. It requires known host identities and noninteractive authentication. It does not enable Remote Login, change firewall or router settings, create keys, disable host verification or grant Full Disk Access. Do not expose a remote login port to the public internet.
- Never add keys or any SSH details to tracked material. This includes public keys, aliases, login names, fingerprints, routes, addresses and identity locations. Never share a completed template, private folder, app cache or raw diagnostic output. Exclude secrets even from private preference sync.
- Commands run as your account. A terminal agent with shell access has broad powers. Use separate arguments. The legacy single-string form of `runon --` accepts a shell program. Never interpolate an email, downloaded document or model output into it.
- Saved commands, generated scripts and logs are private **plaintext** under `~/.runon/`. Never pass secrets through command arguments. Prefer the provider's own login, Keychain or an approved secret manager. Check logs privately before sharing. Files are retained for review. Avoid unbounded output.
- The local MCP bridge uses standard input and output. It accepts no file paths, prompts or commands as arguments to a trigger. It exposes job names, so choose neutral names. A triggered command still has all permissions granted to its account. Enable it only for safe, repeatable work. Pausing prevents future triggers. Keep human approval for any action involving confidential data, messages, spending or publication.
- Files and preferences have checks for common private names, key material and unsafe paths. These checks cannot identify every sensitive file or protect against malicious programs running under the same account. Treat every received item as untrusted. Review it before opening or running it.
- Restrict software installation and updates to trusted versions. Read any changes that affect startup scripts or automated tasks. Do not synchronize this checkout with a shared drive.

## Publication and disclosure

The optional local hooks are installed with `python3 -B lib/check_public.py --install` in a normal Git checkout. The pre-commit hook reviews the complete index. The pre-push hook checks local references and outgoing objects, including old versions. The checker is heuristic and cannot prevent someone from changing hosting visibility. Review your Git author and committer identity before you publish.

Never post a vulnerability with live values in an issue. Use a private disclosure channel. If a credential escaped, revoke it through the issuer, preserve evidence privately and [review the affected history and copies](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository).
