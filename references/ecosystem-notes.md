# Ecosystem-specific notes

Read the section(s) relevant to what `scripts/detect_ecosystem.py` reports. These cover where to find real changelogs, how manifests/lockfiles are structured, and semver quirks to watch for.

## npm / yarn / pnpm (Node.js)

- **Manifests**: `package.json` (direct deps + declared ranges; in a pnpm workspace/monorepo, workspace membership and sometimes catalog/version ranges live in `pnpm-workspace.yaml` instead — if a Dependabot diff seems to point at a `package.json` section that no longer exists, check whether it moved there), lockfiles `package-lock.json` (npm), `yarn.lock` (yarn), `pnpm-lock.yaml` (pnpm) hold the fully-resolved tree including transitives.
- **Changelog sources**: PR body from Dependabot usually embeds release notes; otherwise check `CHANGELOG.md` in the package repo, GitHub Releases, or `npm view <pkg> repository` to find the source repo. `npm diff <pkg>@<old> <pkg>@<new>` can diff actual package contents if you suspect something.
- **Install scripts**: `npm view <pkg>@<version> scripts` shows `preinstall`/`install`/`postinstall`. These are a well-known attack vector — always worth a glance on security-flagged updates.
- **Semver quirks**: `^1.2.3` allows minor/patch bumps automatically for npm-installed (not Dependabot) upgrades; Dependabot PRs for ranges already satisfied by `^`/`~` sometimes only update the lockfile, not `package.json` — check which file actually changed to know if this is a "new range allowed a resolution change" vs "the declared range itself moved."
- **0.x versions**: npm/semver convention treats `0.x` minor bumps as potentially breaking — treat `0.x.y → 0.(x+1).0` like a major bump.
- **Bun**: Bun (`bun.lock`) is a faster alternative runtime+package-manager, but as of 2026 it's mostly adopted by teams already running the Bun runtime rather than a general pnpm/npm replacement — pnpm remains the default for new Node.js projects. Worth knowing the manifest name if it shows up, not worth building dedicated tooling around yet.

## pip / poetry / uv (Python)

- **Manifests**: `requirements.txt` (often unpinned or loosely pinned), `pyproject.toml` + `poetry.lock` (Poetry), `pyproject.toml` + `uv.lock` (uv), `Pipfile`/`Pipfile.lock` (pipenv). As of 2026, `uv` has become the dominant choice for new Python projects (replacing pip/poetry/pyenv in one tool), so `uv.lock` is the most likely lockfile in a modern repo — it's TOML-shaped identically to `poetry.lock` (`[[package]]` blocks with `name`/`version`), which is why `scripts/lockfile_diff.py` parses both with the same pattern.
- **Changelog sources**: PyPI project page links to the repo/changelog; `pip index versions <pkg>` for version list; check `CHANGES.rst`/`CHANGELOG.md`/`HISTORY.md` naming conventions vary by project.
- **Install scripts**: legacy `setup.py`-based sdists can run arbitrary code at build time; wheels (`.whl`) are prebuilt and safer. `pip download --no-deps <pkg>==<version>` then inspect if suspicious.
- **Semver quirks**: Python packaging does not enforce semver — many projects bump major versions for any reason or none. Never infer risk from the version number alone; the changelog is the source of truth.

## Go modules

- **Manifests**: `go.mod` (direct + minimum versions), `go.sum` (checksums of the full resolved set, including transitives).
- **Changelog sources**: check the module's GitHub Releases/tags; Go modules are just tagged commits in the source repo, so `git log old..new` on the upstream repo is often the most reliable changelog.
- **Semver quirks**: Go enforces "import path includes major version" for v2+ (e.g. `github.com/x/y/v2`) — a major bump changes the import path itself, so it shows up as a distinct dependency in the diff, not just a version bump. `go.sum` changes without `go.mod` changes usually mean only a transitive/checksum update.

## Cargo (Rust)

- **Manifests**: `Cargo.toml` (direct deps + version requirements), `Cargo.lock` (fully resolved tree).
- **Changelog sources**: crates.io project page links to repo; most crates keep a `CHANGELOG.md`.
- **Build scripts**: `build.rs` runs arbitrary code at build time — check if a new/changed one appears in an update via `cargo vendor` or by inspecting the crate source.

## Maven / Gradle (Java/Kotlin/JVM)

- **Manifests**: `pom.xml` (Maven) or `build.gradle`/`build.gradle.kts` (Gradle) for direct deps; there's often no single lockfile unless the project explicitly enables one (Gradle lockfiles, Maven doesn't have an equivalent by default) — transitive resolution can shift silently between builds.
- **Changelog sources**: Maven Central / project site links; release notes are often on the project's GitHub Releases.
- **Semver quirks**: JVM ecosystem is inconsistent about semver; watch specifically for minimum-JDK-version bumps in release notes, a common silent breaking change.

## Composer (PHP)

- **Manifests**: `composer.json` (direct deps + ranges), `composer.lock` (resolved tree).
- **Changelog sources**: Packagist project page links to repo; check `CHANGELOG.md`.

## Bundler (Ruby)

- **Manifests**: `Gemfile` (direct deps + ranges), `Gemfile.lock` (resolved tree).
- **Changelog sources**: RubyGems project page links to repo; check `CHANGELOG.md`; `gem info <name> --remote` for metadata.

## NuGet (.NET)

- **Manifests**: `*.csproj`/`*.fsproj` (PackageReference entries, direct deps + version ranges), `packages.config` (older-style, per-project). There's no single universal lockfile — `packages.lock.json` exists but is opt-in per project (`<RestorePackagesWithLockFile>true</RestorePackagesWithLockFile>`), similar to the Maven/Gradle caveat above; transitive resolution can shift silently between builds when it's not enabled.
- **Changelog sources**: NuGet.org project page links to the repo; most packages keep a `CHANGELOG.md` or GitHub Releases page.
- **Semver quirks**: .NET packaging generally follows semver, but watch for target-framework floor bumps (`net6.0` → `net8.0`) in release notes — a common silent breaking change for consumers on an older runtime.

## General cross-ecosystem tip

Whatever the ecosystem, if a lockfile changed but the corresponding manifest (`package.json`, `requirements.txt`, `go.mod`, etc.) did not, the PR only moved a *resolution* within an already-allowed range — still worth the same scrutiny (it can still pull in a compromised transitive package) but it means the "declared intent" didn't change, only what got resolved.
