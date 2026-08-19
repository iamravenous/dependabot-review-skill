#!/usr/bin/env python3
"""
Detect which package ecosystem(s) a Dependabot/Renovate PR touches, and extract
the package name + old/new version + bump size (major/minor/patch) for each
changed manifest/lockfile it can parse.

Usage:
    # From a list of changed file paths (e.g. `gh pr view N --json files -q '.files[].path'`
    # or `git diff --name-only base...head`), one per line via stdin:
    git diff --name-only origin/main...HEAD | python3 detect_ecosystem.py --file-list -

    # From an actual unified diff (e.g. `gh pr diff N` or `git diff`), which lets it also
    # extract old/new versions directly from the +/- lines:
    gh pr diff 123 > pr.diff && python3 detect_ecosystem.py --diff pr.diff

    # From a repo path, to just list which ecosystems are present at all:
    python3 detect_ecosystem.py --repo /path/to/repo

Output is JSON on stdout: a list of findings, each with ecosystem, manifest file,
and (when extractable) package/old_version/new_version/bump.

This is a best-effort heuristic parser, not a full manifest parser for every
ecosystem — when it can't confidently extract a version bump from a diff, it
still reports the ecosystem and file so you know where to look manually.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ECOSYSTEM_MANIFESTS = {
    "npm": ["package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml"],
    "pip": ["requirements.txt", "requirements-*.txt", "pyproject.toml", "poetry.lock",
            "Pipfile", "Pipfile.lock", "uv.lock"],
    "go": ["go.mod", "go.sum"],
    "cargo": ["Cargo.toml", "Cargo.lock"],
    "maven": ["pom.xml"],
    "gradle": ["build.gradle", "build.gradle.kts", "gradle.lockfile"],
    "composer": ["composer.json", "composer.lock"],
    "bundler": ["Gemfile", "Gemfile.lock"],
    "nuget": ["*.csproj", "packages.config", "*.fsproj"],
}


def match_ecosystem(filename):
    base = Path(filename).name
    for eco, patterns in ECOSYSTEM_MANIFESTS.items():
        for pat in patterns:
            if pat.startswith("*"):
                if base.endswith(pat[1:]):
                    return eco
            elif base == pat:
                return eco
    return None


def semver_bump(old, new):
    def parts(v):
        v = re.split(r"[+-]", v.lstrip("v"))[0]
        nums = re.findall(r"\d+", v)
        return [int(n) for n in nums[:3]] + [0] * (3 - len(nums[:3]))
    try:
        o, n = parts(old), parts(new)
    except Exception:
        return None
    if o[0] != n[0]:
        return "major" if n[0] > o[0] else "downgrade"
    if o[1] != n[1]:
        return "minor" if n[1] > o[1] else "downgrade"
    if o[2] != n[2]:
        return "patch" if n[2] > o[2] else "downgrade"
    return "none"


# Patterns to pull an old->new version pair out of a unified diff hunk for common manifests.
VERSION_LINE_PATTERNS = [
    # package.json: "pkg": "^1.2.3"
    re.compile(r'"([A-Za-z0-9@_./-]+)"\s*:\s*"[~^]?v?(\d[\w.\-+]*)"'),
    # requirements.txt: pkg==1.2.3 / pkg>=1.2.3
    re.compile(r'^([A-Za-z0-9_.\-]+)\s*[=<>~!]{1,2}=?\s*v?(\d[\w.\-+]*)'),
    # go.mod: require pkg v1.2.3  /  pkg v1.2.3
    re.compile(r'([A-Za-z0-9_./-]+)\s+v(\d[\w.\-+]*)'),
    # Cargo.toml: pkg = "1.2.3"
    re.compile(r'^([A-Za-z0-9_-]+)\s*=\s*"v?(\d[\w.\-+]*)"'),
]


def extract_from_diff(diff_text):
    findings = {}  # (file, package) -> {old, new}
    current_file = None
    for line in diff_text.splitlines():
        if line.startswith("+++ b/") or line.startswith("+++ "):
            current_file = line.split("\t")[0].replace("+++ b/", "").replace("+++ ", "").strip()
            continue
        if not current_file:
            continue
        eco = match_ecosystem(current_file)
        if not eco:
            continue
        sign = None
        if line.startswith("-") and not line.startswith("---"):
            sign = "old"
        elif line.startswith("+") and not line.startswith("+++"):
            sign = "new"
        else:
            continue
        content = line[1:]
        for pat in VERSION_LINE_PATTERNS:
            m = pat.search(content.strip())
            if m:
                pkg, ver = m.group(1), m.group(2)
                key = (current_file, pkg)
                findings.setdefault(key, {"ecosystem": eco, "file": current_file, "package": pkg})
                findings[key][sign + "_version"] = ver
                break
    results = []
    for (file, pkg), data in findings.items():
        old_v = data.get("old_version")
        new_v = data.get("new_version")
        entry = {
            "ecosystem": data["ecosystem"],
            "file": file,
            "package": pkg,
            "old_version": old_v,
            "new_version": new_v,
        }
        if old_v and new_v and old_v != new_v:
            entry["bump"] = semver_bump(old_v, new_v)
            results.append(entry)
    return results


def scan_repo(repo_path):
    found = set()
    repo = Path(repo_path)
    for eco, patterns in ECOSYSTEM_MANIFESTS.items():
        for pat in patterns:
            if pat.startswith("*"):
                if list(repo.rglob(pat)):
                    found.add(eco)
            else:
                if list(repo.rglob(pat)):
                    found.add(eco)
    return sorted(found)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--diff", help="Path to a unified diff file, or '-' for stdin")
    g.add_argument("--file-list", help="Path to a newline-separated list of changed files, or '-' for stdin")
    g.add_argument("--repo", help="Path to a repo to scan for ecosystem manifests (no version extraction)")
    args = ap.parse_args()

    if args.diff:
        text = sys.stdin.read() if args.diff == "-" else Path(args.diff).read_text()
        results = extract_from_diff(text)
        if not results:
            print(json.dumps({"note": "No version bumps confidently extracted from diff. "
                                       "Manifests touched (if any) still need manual inspection.",
                               "findings": []}, indent=2))
        else:
            print(json.dumps(results, indent=2))
    elif args.file_list:
        text = sys.stdin.read() if args.file_list == "-" else Path(args.file_list).read_text()
        files = [l.strip() for l in text.splitlines() if l.strip()]
        seen = {}
        for f in files:
            eco = match_ecosystem(f)
            if eco:
                seen.setdefault(eco, []).append(f)
        print(json.dumps([{"ecosystem": e, "files": fs} for e, fs in seen.items()], indent=2))
    elif args.repo:
        print(json.dumps({"ecosystems_present": scan_repo(args.repo)}, indent=2))


if __name__ == "__main__":
    main()
