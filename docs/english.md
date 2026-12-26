# Astra Delegate · Quick start

[中文首页](../README.md) · [Practice](../skills/astra-delegate/references/practice.md) · [MIT](../LICENSE)

Astra Delegate helps an assistant learn **when a choice should change**. A curator might put artwork first on a keepsake and directions first on a visitor guide. The curator can still reserve the final picture. A one-off venue change may alter today's draft without rewriting the curator's preferences.

The repository includes an Agent Skill, a no-account browser workshop and an optional local tool. It ships with fictional examples. You bring the decisions and, if you want help interpreting them, your own assistant. No model training is involved.

## Try one task

Download the ZIP from the repository's **Code** menu and extract it. Open `start.html` locally to try the Chinese workshop. It can create, edit, select and download a small set of preferences as JSON. Imported cards start unchecked. Refreshing the page drops the in-page list.

For a text-only assistant, copy and adapt this example. No installation required.

> For an exhibition keepsake, lead with the artwork. For wayfinding, lead with the address. I pick the final image. Tomorrow's show moved to the North Hall, doors open at 2 pm. Draft a keepsake invitation for returning guests. Use these preferences only for this task. Do not save, send or publish anything.

Check that the move is hard to miss, the image is left for you to choose and the assistant has produced a usable draft. If it assumes that every future invitation should lead with the address, correct the scope.

## Install the Skill

Run **one** command from the extracted folder. Replace the example path with an existing project directory you trust. Use Python 3.9 or newer. There is no package install or API key.

```sh
python3 -I -B install.py codex --project "/path/to/project"
python3 -I -B install.py claude --project "/path/to/project"
```

- Add `--dry-run` to check the destination. To install for the current system user, replace `--project "/path/to/project"` with `--user`.
- Manual install also works. Copy the entire [skill directory](../skills/astra-delegate) under `.agents/skills/` for Codex or `.claude/skills/` for Claude Code. Start a new session in that project. Use `$astra-delegate` in Codex or `/astra-delegate` in Claude Code. If the host asks, review the files and host permissions first.
- The skill can respond in English. Its detailed guides and workshop are primarily in Chinese. Codex was exercised on fictional tasks. Claude Code installation and discovery were checked. Its model responses remain untested.
- To update, first inspect the existing copy. Back up any edits outside the checkout, move only the installed `astra-delegate` folder aside and install the new version. To uninstall, remove only that folder. Removing a skill leaves your separate data untouched.

## Run the local examples

These examples do not use a model or create a vault.

```sh
tool=skills/astra-delegate/scripts/astra.py
python3 -I -B "$tool" demo
python3 -I -B "$tool" validate < examples/invitation.json
python3 -I -B "$tool" try < examples/task.json
python3 -I -B "$tool" replay < examples/replay.json
python3 -I -B "$tool" compare < examples/compare.json
python3 -I -B -m unittest discover -s tests
```

In the `try` example the curator's usual choice differs from the recommended draft. The final choice is reserved. The tool grants no authority. In the replay, the first case has no previous evidence. A reported agreement rate includes only predictions on independently answered questions. Also check coverage and the raw counts.

## What you keep

An example of a portable card follows. Conditions match exact text. A missing relevant fact can cause the tool to abstain.

```json
{"format":"astra-cards/1","cards":[{"domain":"invitation","axis":"opening","when":{"purpose":"keepsake"},"unless":[{"venue":"changed"}],"choice":"artwork first"}]}
```

You can keep short cards yourself. A separate optional vault supports approval, explanation, suspension, replacement and deletion. Ask the assistant to use only a directory and alias you specify. Keep that directory on a private local POSIX filesystem outside checkouts, synced folders and installed skills. The vault is **plaintext**. The alias helps catch mistakes. Other processes using your account can access the same files.

Use `inspect-forget` before `forget` to review related revisions. `clear` removes the records from a selected vault. Exports, backups and host history are independent. Never share a real vault, even in a bug report. Any private text sent to a hosted assistant is subject to that service's handling.

[Storage and deletion](privacy.md) · [Command reference](../skills/astra-delegate/references/commands.md) · [Validation limits](validation.md) · [Contributing](../CONTRIBUTING.md)

Host references include the [Agent Skills specification](https://agentskills.io/specification), [Codex skills guide](https://learn.chatgpt.com/docs/build-skills) and [Claude Code skills guide](https://code.claude.com/docs/en/skills).
