# dependabot-review

An [Agent Skill](https://www.skills.sh/) that reviews Dependabot (or Renovate/other bot) dependency-update pull requests for risk, vulnerabilities, and breaking changes before you merge them.

Green CI and a bot's "safe to merge" comment aren't evidence. This skill goes further: it reads the actual changelog for behavioral changes, greps your codebase for every place the changed APIs are used, checks PR and branch staleness and prior art, and, where relevant, runs the real build, lint, and test tooling in a disposable worktree. It's built to catch the risks a rubber-stamp review misses.

## Install

Via the [skills](https://www.skills.sh/) CLI (installs and wires it up for your agent automatically):

```bash
npx skills add iamravenous/dependabot-review-skill
```

That also accepts a full repository URL, if you'd rather not rely on the GitHub-shorthand form:

```bash
npx skills add https://github.com/iamravenous/dependabot-review-skill
```

### Manual install (no CLI)

Clone the repo and drop it straight into your skills directory. For Claude Code, that's `.claude/skills/` (project-level) or `~/.claude/skills/` (personal, applies across projects):

```bash
git clone https://github.com/iamravenous/dependabot-review-skill ~/.claude/skills/dependabot-review
```

No build step, no dependencies to install ahead of time. See Requirements below for what's actually needed to run it.

## Requirements

- `gh` CLI, authenticated. Needed for GitHub-PR mode (reading PR metadata, diffs, alerts, branch staleness, prior-art checks), but not required if you're only reviewing a local checkout or branch. If it's missing, the skill offers to install and authenticate it. If you decline, it falls back to local-checkout-only review and explicitly states which GitHub-dependent checks it skipped, rather than silently dropping them.
- Python 3. The scripts under `scripts/` are stdlib-only, so no `pip install` is needed. If Python 3 isn't available, the skill falls back to the manual `grep`/API-call equivalents described inline in `SKILL.md`.
- `rg` (ripgrep), optional. It speeds up codebase searches, and the scripts already fall back to a pure-Python search if it's not on `PATH`, so no action is needed.

## Use

Trigger it by sharing a Dependabot/Renovate PR link or number, or asking things like:

- "Should I merge this dependency update?"
- "Is this package bump safe?"
- "Review PR #123"
- "Triage all my open Dependabot PRs"

It also triggers proactively on version bumps in any package ecosystem (npm, pip, Go, Maven, Cargo, Composer, Bundler, and others) and on supply-chain concerns, even without saying "Dependabot" by name.

## What it does

1. **Get your bearings**: Reads the PR diff/body or local branch, and detects the ecosystem(s) involved.
2. **Branch health, prior art, and diff currency**: Checks PR staleness, searches for prior PRs and alerts on the same package, and confirms the diff still applies to current main.
3. **Classifies risk**: Is it security-motivated (via the alerts/advisories API, not just PR framing), how big is the semver jump, and what's the blast radius.
4. **Reads the changelog**: Extracts concrete breaking changes, not just "what version changed."
5. **Checks for supply-chain red flags**: Maintainer changes, install-time scripts, lockfile drift, typosquatting.
6. **Cross-checks other review bots** (Greptile, CodeRabbit, etc.): Reconciles their findings against its own, and checks whether their comments are stale relative to the current PR head.
7. **Searches the codebase for real impact**: Every call site of the changed APIs, plus a mandatory build, lint, and test run in a disposable git worktree when the PR touches tooling or a lockfile.
8. **Writes a verdict**: A structured, senior-engineer-style report with risk tier, branch status, prior art, supply-chain notes, codebase impact, and a decisive recommendation (merge as-is, merge after a specific action, hold, blocked on another PR, or superseded and closed).

## Output format

Each package gets a structured verdict:

```
## [package] [old_version] → [new_version] ([ecosystem])

**Risk:** Low / Medium / High / Critical / Obsolete
**Type:** security fix (GHSA-xxxx / CVE-xxxx) | feature/minor | major/breaking | transitive-only

**Branch status:** up to date / N commits behind [base] (Xd old) — auto-rebase [enabled/disabled] / needs manual update or recreate.
**Prior art:** none found / PR #NNN (closed/merged) already addressed this — [what it did] / open alert #NNN for [package] still unresolved.

**Change:** 1-3 sentences on the concrete substance of the update — what the new version actually does differently.

**Supply chain:** clean, or the specific red flags found.

**Impact on the repo:** the specific files/call-sites affected and whether they're exercised by the change, with test coverage over them.

**Recommendation:** merge as-is / merge after [specific action] / hold — needs [specific manual step] / request changes because [reason] / blocked on #[other PR] — [why] / superseded — close ([why]).
```

When reviewing several PRs at once, it leads with a one-line summary table first:

| PR | Package | Tier | Status | Recommendation |
|----|---------|------|--------|-----------------|
| #2017 | react-router 7.18.0→7.18.2 | Low | ok | merge as-is |
| #1884 | pnpm/action-setup 4→6 | Medium | stale | merge after rebase |
| #1875 | lodash 4.17.23→4.18.1 | Obsolete | blocked | superseded — close |

## Structure

```
SKILL.md                        # the workflow itself
references/
  ecosystem-notes.md             # per-ecosystem changelog sources, semver quirks
  risk-checklist.md              # supply-chain & breaking-change checklist
scripts/
  detect_ecosystem.py            # identifies ecosystem(s) + version bump from a diff
  find_usages.py                 # finds import/call sites of a package across a codebase
  lockfile_diff.py               # diffs two lockfiles for the full added/removed/changed set
```

## License

MIT
