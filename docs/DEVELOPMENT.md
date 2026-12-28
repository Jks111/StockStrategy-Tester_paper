# Parallel development on QuantLab

[GitHub task index](https://github.com/Jks111/StockStrategy-Tester_paper/issues/4) · [Current reservations and research history](https://github.com/Jks111/StockStrategy-Tester_paper/tree/codex/coordination) · [Laptop setup](PAPER_WORKER_GUIDE.md#development-on-both-pcs)

Both development clones share `origin/dev`. The paper installation is a separate laptop clone on `main`. Keep both development workers stopped. A task may publish to `dev` only. Merging into `main` always requires a new explicit user request.

## How chats communicate

Use a GitHub issue for the conversation and the Git board for the reservation. Codex reads and updates the issues through the connected GitHub tools. The Python helper uses normal Git authentication and an issue number. It does not need an API token or read chat history. It cannot verify issue contents or close issues itself. If issue access fails, preserve work, report the gap and retry. Never publish private paths, credentials, raw datasets, account data or personal details in either channel.

The [board](https://github.com/Jks111/StockStrategy-Tester_paper/tree/codex/coordination) is authoritative for file ownership. Each change advances the metadata branch `codex/coordination` from its last fetched commit. Two concurrent writers cannot both replace it. If Git rejects a race, read the board again and retry only if compatible. The board contains `tasks.json` and a generated Markdown view. Never merge that branch into application code. It stays separate from the paper worker.

## Begin a task

1. From the repository root check `git status -sb`, the origin URL and `git config --local --get quantlab.machineRole`. Expect a clean `dev` tracking `origin/dev` and role `development`. For an older development checkout, fetch and fast-forward `dev` first. Use a separate clone per concurrent task. Never copy a clone's Git configuration, paper permission, environment or databases.
2. Run `board` and inspect open GitHub issues, including comments. Look for related changes even when files differ. Register a new issue using the GitHub connector, or reuse the matching open issue if unclaimed. Include `[QuantLab]` in the title, PC, planned paths, dependencies and tests. Leave the permanent index #4 open. Read-only questions need no issue.
3. Use the actual issue number and choose `desktop` or `laptop`. Examples below use invented issue numbers. In PowerShell, check the exit code after **each** command. Stop on failure.

```powershell
$python = '.\.venv\Scripts\python.exe'
$tool = 'scripts/coordinate.py'
& $python -B $tool board
& $python -B $tool start --issue 101 --pc desktop --slug chart-colors --title "Improve chart contrast" --files src/quantlab/ui/style.css tests/test_http.py
```

A successful start refreshes and fast-forwards `dev`, reserves the paths and switches to `codex/desktop-101-chart-colors`. Post the branch and scope to the issue. The branch is local until publication. Other chats see the reservation immediately. A random identifier stored in the clone's Git configuration distinguishes the owner. Never commit it to application code.

## During work

```powershell
& $python -B $tool check --watch 300
```

Run the watcher in a separate terminal during long tasks and monitor its output. It rechecks every five minutes, shows other active tasks when the board changes and stops on problems. Stop it with Ctrl+C before publishing. The watcher only reads state. It cannot refresh another chat's context directly. Check issues at milestones and respond to new blockers.

```powershell
& $python -B $tool reserve src/quantlab/ui/app.js
& $python -B $tool update working --note "Chart colors ready. Checking keyboard focus."
& $python -B $tool check
```

Reserve additional files **before** editing them. Paths are relative to the repository root. A directory covers descendants. Comparisons ignore case and accept Windows separators. Globs and private data paths are excluded. Include both sides of renames. Claims cover working, testing and blocked tasks. Scope checks include committed, staged, unstaged and untracked non-ignored files. Review changes manually for privacy and behavioral conflicts too.

If another task holds a path, leave it alone. Comment on both issues, coordinate a handoff, or split the work. Mark blocked work with `update blocked --note "..."`. Stale reservations are flagged after 24 hours and never auto-released. Only the owner should cancel abandoned work, using its task branch and `cancel --issue 101 --note "Reason and remaining work"`. Cancellation releases the paths but preserves the branch and edits. Record the outcome and close the issue. If the owner clone is lost, escalate for manual review. Never silently steal a reservation.

## Simulation studies

Read the [experiment log](QUANTLAB_EXPERIMENT_LOG.md), previous reports, active hypotheses, completed decisions and local saved trials before a new study. Use the existing research mandate. Check equivalent ideas and overlapping periods manually. Only identical active hypothesis text is detected automatically.

```powershell
& $python -B $tool start --issue 102 --pc laptop --slug entry-study --title "Entry timing study" --files 'scripts/experiments/entry_{cycle}.py' 'docs/research/ENTRY_{cycle}.md' --hypothesis "A delayed bid reduces reversals" --datasets "Replace with verified data IDs and fingerprints" --assumptions "Record test dates, execution costs, benchmark and decision threshold"
```

Supply all three research options. The next number follows the highest recorded log heading or board allocation, including cancelled studies. Use the returned zero-padded number for scripts, reports and local trials. Keep raw data private. Report exclusions, stress tests, returns after costs, drawdown, exposure, frequency, failed variants, dataset fingerprints and next decisions in the study report.

To avoid serializing all research, reserve the shared log only at the end. Refresh `origin/dev` and integrate any new work before appending. If the log is busy, keep the separate report on your task branch and wait for its owner to publish.

```powershell
& $python -B $tool reserve docs/QUANTLAB_EXPERIMENT_LOG.md
```

Append one new `## NNN` heading with the assigned number, protocol, evidence, decision and report link. Keep existing text intact. Studies can finish out of order. Use the publication note for the result, decision and next step. Do not equate an unsuccessful study with a cancelled task. Publish negative findings too.

## Integrate and finish

1. Run `check`, inspect `git status -sb`, stage explicit task paths and review `git diff --cached` and `git diff --cached --check`. Commit only reviewed work. If `dev` advanced, inspect the incoming changes. With local work safely committed on the task branch, integrate `git merge --no-edit origin/dev`. Resolve conflicts carefully and preserve both PCs' contributions. Review the combined result. Never reset, overwrite or force-push to solve a conflict.
2. Post the testing status to GitHub and run the following from the clean task branch.

```powershell
& $python -B $tool update testing --note "Ready for integration tests"
& $python -B $tool check
& $python -B $tool publish --note "Describe the result, limitations and next decision"
```

3. Publication runs the full unit suite and Ruff checks on scripts and tests. It checks the clean commit, scope and updated board again. One atomic Git push publishes the task branch and `dev` and marks the task done, releasing its reservations. No part of a rejected push is accepted. If the network fails after submission, inspect the remote before retrying. The helper confirms the published commit and returns to a fast-forwarded local `dev`. Task branches are retained for review. Do not delete unpublished work.
4. Verify `git ls-remote origin refs/heads/dev refs/heads/main`, the board and local status. Close only the matching issue with the commit, test results and remaining risks. If Git integration succeeded but closing the issue failed, retry the issue update separately. Report the exact status to the user.

These checks apply to cooperating chats using the helper. They do not prevent manual Git pushes outside the workflow. No background service runs on either PC.
