# Grok: stop the approval prompts

Every approval prompt costs you a context switch, and a stalled agent wastes its time.

1. Merge `config.toml` from this folder into `~/.grok/config.toml`.
2. Check it: `grok inspect` should list your rules under "Permissions" with `0 skipped`.
3. Back to asking: set `permission_mode = "auto"` or `"ask"`, or press `Shift+Tab` in a session.

`permission_mode = "auto"` is already the TUI default, so setting it changes nothing.
`always-approve` skips ordinary prompts. `deny` rules and hooks still apply.
Add a deny rule for anything you never want an agent to run.

One-off alternative: `grok --always-approve` (alias `--yolo`) or `/always-approve` in a session.
