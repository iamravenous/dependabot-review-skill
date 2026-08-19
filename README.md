# dependabot-review

An [Agent Skill](https://www.skills.sh/) that reviews Dependabot (or Renovate/other bot) dependency-update pull requests for risk, vulnerabilities, and breaking changes — before you merge them.

Green CI and a bot's "safe to merge" comment aren't evidence. This skill goes further: it reads the actual changelog for behavioral changes, greps your codebase for every place the changed APIs are used, checks PR/branch staleness and prior art, and — where relevant — runs the real build/lint/test tooling in a disposable worktree. It's built to catch the risks a rubber-stamp review misses.

## Install

```bash
npx skills add iamravenous/dependabot-review
```

## Use

Trigger it by sharing a Dependabot/Renovate PR link or number, or asking things like:

- "Should I merge this dependency update?"
- "Is this package bump safe?"
- "Review PR #123"
- "Triage all my open Dependabot PRs"

It also triggers proactively on version bumps in any package ecosystem — npm, pip, Go, Maven, Cargo, Composer, Bundler, and others — and on supply-chain concerns, even without saying "Dependabot" by name.

## What it does

1. **Get your bearings** — reads the PR diff/body or local branch, detects the ecosystem(s) involved.
2. **Branch health, prior art, and diff currency** — checks PR staleness, searches for prior PRs/alerts on the same package, confirms the diff still applies to current main.
3. **Classifies risk** — security-motivated (via the alerts/advisories API, not just PR framing), semver jump size, blast radius.
4. **Reads the changelog** — extracts concrete breaking changes, not just "what version changed."
5. **Checks for supply-chain red flags** — maintainer changes, install-time scripts, lockfile drift, typosquatting.
6. **Cross-checks other review bots** (Greptile, CodeRabbit, etc.) — reconciles their findings against its own, and checks whether their comments are stale relative to the current PR head.
7. **Searches the codebase for real impact** — every call site of the changed APIs, plus a mandatory build/lint/test run in a disposable git worktree when the PR touches tooling or a lockfile.
8. **Writes a verdict** — a structured, senior-engineer-style report with risk tier, branch status, prior art, supply-chain notes, codebase impact, and a decisive recommendation (merge / merge after X / hold / blocked on another PR / superseded — close).

## Output format

Each package gets a structured verdict:

```
## [package] [old_version] → [new_version] ([ecosystem])

**Risk:** Low / Medium / High / Critical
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
  lockfile_diff.py                # diffs two lockfiles for the full added/removed/changed set
```

## License

MIT
