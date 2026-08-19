# Supply-chain & breaking-change risk checklist

Use this as a reference during step 4 (and as background for step 3) of the main workflow. Not every item applies to every update — a transitive dev-only patch bump needs almost none of this; a major bump of a runtime/security-sensitive dependency needs most of it.

## Package provenance / trust signals

- **Maintainer change**: did ownership/publishing rights transfer recently (check npm's "maintainers" list history, PyPI project page, or the repo's commit/release history for a sudden change in who's cutting releases)? Account takeovers and "maintainer donates project to a stranger who then ships malware" are real, recurring supply-chain attack patterns.
- **Publish source mismatch**: does the published package on the registry actually match the tagged source on GitHub/GitLab? A mismatch (extra files, different minified output) is a strong signal to inspect the tarball directly.
- **New/unfamiliar publisher identity**, especially for a package that previously had a small, stable set of maintainers.
- **Sudden metadata changes**: license change, repository URL change, description/keywords stuffed with unrelated popular terms (used to game search/typosquat discovery).

## Install-time and build-time code execution

- **npm**: `preinstall`/`install`/`postinstall` scripts in `package.json` — new ones, or changed ones, run arbitrary code the moment the package is installed, before any of your code runs. Check `npm view <pkg>@<version> scripts`.
- **pip**: custom `setup.py` build steps (vs. a static `pyproject.toml`/`setup.cfg`) can execute arbitrary code at install time; wheels are generally safer than sdists in this respect.
- **Other ecosystems**: Go modules and Cargo builds can still run build scripts (`build.rs` in Rust) or `go generate` hooks — check for new ones.
- Any of the above appearing for the first time in an update (not present in the previous version) is a high-signal red flag deserving a direct look at the script contents.

## Content anomalies

- Minified/obfuscated code appearing in a package that previously shipped readable source, or obfuscation appearing only in a *new* file within the package.
- Package size jump disproportionate to the changelog's description of the release ("fix typo in README" shouldn't 10x the tarball).
- New binary blobs, especially platform-specific binaries fetched or embedded that weren't there before.
- New outbound network calls at runtime or install time to unfamiliar hosts (telemetry "beaconing" is sometimes legitimate and disclosed — check whether it's documented and opt-in).

## Typosquatting / confusion (mainly relevant to *new* dependencies, but check on unusual grouped updates too)

- Package name is a near-miss of a popular package (character swap, extra hyphen, different scope) and Dependabot is bumping it because it appeared in a lockfile you didn't expect.
- Version number that's suspiciously high relative to the package's normal cadence (e.g. jumping straight to `99.0.0`) — sometimes used to win dependency-resolution priority.

## Transitive dependency changes

- A lockfile diff for one direct-dependency bump often changes many transitive packages. Run `scripts/lockfile_diff.py` and look specifically for: brand-new transitive packages that weren't pulled in before, and any transitive package whose *major* version changed even though the direct dependency's changelog didn't mention it (can indicate the maintainer loosened a version constraint).
- Separately from trust signals: when the lockfile diff shows packages changing *outside* what Dependabot's own changelog claims to touch, check the repo's open Dependabot alerts for those specific swept-in packages before treating the diff as noise. A loosened range can silently pull in a package version that trips this repo's own policy (e.g. a minimum-release-age gate) even though it poses no supply-chain risk itself — that's a policy collision on an unrelated package, worth flagging distinctly from the PR's own package.

## Breaking-change signal words to search for in changelogs

When skimming release notes, these phrases reliably correlate with real impact worth checking against your codebase:

`BREAKING`, `breaking change`, `removed`, `deprecated`, `renamed`, `no longer`, `now requires`, `minimum supported`, `default changed`, `default is now`, `behavior change`, `migration guide`, `upgrade guide`.

## License changes

- A dependency relicensing (e.g. permissive → source-available/BSL, or adding new restrictions) is a business/legal risk, not just a technical one — flag it even if the code itself is unaffected, since the org's legal/compliance process (not this skill) needs to decide.
