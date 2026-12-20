# Phoenix Terminal

The [Phoenix Breath 2.0 proposal](phoenix-breath-2.md) covers shared runtime limits, visible worker budgets and D1 autonomy across terminal, desktop and headless sessions.

Phoenix should use one local engine for the Windows app, the phone, the interactive terminal and scripts. The terminal should open in the current project, accept a request in plain language, show the edits and report which checks actually ran. This is a design recommendation based on published documentation. The products were not performance-tested against each other.

## What to borrow

| Product | What Phoenix should borrow | Cost or pitfall to avoid in Phoenix |
|---|---|---|
| OpenCode | A background service owns sessions, permissions and tool execution. Clients can reconnect. [CLI guide](https://opencode.ai/docs/cli/) | Launching each client could duplicate models in RAM. Give the engine one owner and show whether the terminal is connected. |
| Codex | A one-shot command can emit structured events and an exit status. Use it to replay real tasks and collect evidence. [Non-interactive mode](https://developers.openai.com/codex/noninteractive/) | An event stream is useful to scripts and noisy to people. Show a short result by default and expand the evidence on demand. |
| Claude Code | Queue a correction during work, stop the current task, and rewind file edits. [How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works) | A file checkpoint cannot undo a push or a remote action. Identify the effect before asking for approval. |
| Aider | Give the model a compact map of relevant code and show the change since the last turn. [Repo map](https://aider.chat/docs/repomap.html) · [Git integration](https://aider.chat/docs/git.html) | Automatic commits can mix with a developer’s own work. Preserve existing edits and let the user choose when to commit. |
| Gemini CLI | A checkpoint can capture the file state, conversation and proposed tool call together. [Checkpointing](https://geminicli.com/docs/cli/checkpointing/) | Repository-wide snapshots add storage and can include large assets. Exclude model weights and build outputs from Phoenix checkpoints. |
| GitHub Copilot CLI | A user can explain why they declined a tool call and steer the task without starting again. [CLI guide](https://docs.github.com/en/copilot/concepts/agents/about-copilot-cli) | GitHub actions introduce account and network dependencies. Make local coding and testing work offline. |
| Crush | Change models within a project session while keeping its context. [Project](https://github.com/charmbracelet/crush) | Asking the user to select a model at each handoff defeats Smart Auto. Show the actual model in expandable details. |
| Pi | Reload useful parts of a session and branch from earlier turns. [Coding agent](https://github.com/earendil-works/pi/tree/main/packages/coding-agent) | Extensions can execute with the user’s permissions. Show what an extension can do before enabling it. |
| Cline | Attach a named file from the prompt and put explicit time limits on unattended jobs. [CLI guide](https://docs.cline.bot/cline-cli/overview) | A timed-out command still needs an honest result. Preserve partial work and identify the failed check. |
| Qwen Code | Interactive and scripted use, local providers and teams of agents. [Project](https://github.com/QwenLM/qwen-code) | Four agents can consume RAM without improving an answer. Count only workers that actually return useful work. |
| goose | Turn a proven workflow into a reusable recipe with inputs and tools. [Recipes](https://goose-docs.ai/docs/guides/recipes/) | Importing a recipe can also introduce tools. Keep imports reviewable and load only the selected workflow. |
| Kimi Code CLI | Use the result of a command or file read to choose the next action. [Project](https://github.com/MoonshotAI/kimi-code) | A small model cannot carry an entire repository in its prompt. Retrieve the relevant files and verify its edits. |
| Kiro CLI | Use the same agent across interfaces and queue a follow-up while work continues. [CLI guide](https://kiro.dev/docs/cli/) | A queued message can refer to a changed file. Show queued instructions and let the user revise them. |
| Factory Droid | Give a worker a defined assignment inside a larger job. [CLI overview](https://docs.factory.com/droid-cli/overview) | Concurrent edits can conflict. Start with read-only helpers and one worker responsible for applying the final patch. |
| Amp | Resume work across interfaces. [Documentation](https://ampcode.com/docs) | Phoenix already isolates device profiles. An explicit pairing or handoff should control which conversation another client opens. |
| Mistral Vibe | Start with a small loop that reads files, edits them and runs commands. [Project](https://github.com/mistralai/mistral-vibe) | Asking about every read slows work. Remember scoped permission choices and ask again when the requested access expands. |

## First release

1. Move turn execution and cancellation out of the desktop window. Have a single per-user host own the gatekeeper, D1, the worker pool and session permissions. Use a local connection by default and retain the existing pairing requirement for LAN devices.
2. Ship three entry points. `phoenix` opens the terminal UI in the current folder. `phoenix run "task"` runs once, optionally emitting JSON events. `phoenix serve` runs the host without a window. The desktop and terminal can share a running host.
3. Put the conversation and prompt in the foreground. One expandable activity line shows the running action, actual workers, elapsed time and remaining context. Offer a diff view, test output, stop, undo and resume.
4. Give the first version project-scoped search, read, patch and test execution. Preserve uncommitted user edits. Display the test command and its real exit status. Require a deliberate choice for publishing, destructive changes and wider access.

**Acceptance test.** From a project with a deliberately failing test, ask Phoenix to fix it. It must reproduce the failure, show the change, rerun the same test and preserve an unrelated user edit. Close and reopen the terminal, resume the session and undo just Phoenix’s edit. Repeat the task through the one-shot CLI and compare the recorded outcomes. With the desktop and terminal both open, verify that the host loads one gatekeeper.
