#!/usr/bin/env python3
"""
Summarize what actually changed in a lockfile between two versions — the full
resolved set, not just the one direct dependency Dependabot is bumping. This
is how you catch "the changelog only mentioned pkg X, but the lockfile also
pulled in three new transitive packages."

Supports: package-lock.json (npm), yarn.lock, pnpm-lock.yaml, poetry.lock,
Cargo.lock, Gemfile.lock, composer.lock. For go.sum, pass it directly — the
format is simple enough that the generic line-based fallback handles it.

Usage:
    python3 lockfile_diff.py --old old_package-lock.json --new new_package-lock.json
    # or, from git, dump both versions first:
    git show origin/main:package-lock.json > /tmp/old.json
    git show HEAD:package-lock.json > /tmp/new.json
    python3 lockfile_diff.py --old /tmp/old.json --new /tmp/new.json

Output JSON: {"added": [{"name":..., "version":...}], "removed": [...],
              "changed": [{"name":..., "old_version":..., "new_version":...}]}
"""
import argparse
import json
import re
import sys
from pathlib import Path


def parse_npm_lock(text):
    data = json.loads(text)
    pkgs = {}
    if "packages" in data:  # npm v7+ lockfile format
        for path, info in data["packages"].items():
            if not path:
                continue
            name = info.get("name") or path.split("node_modules/")[-1]
            ver = info.get("version")
            if name and ver:
                pkgs[name] = ver
    elif "dependencies" in data:  # legacy format
        def walk(deps):
            for name, info in deps.items():
                if info.get("version"):
                    pkgs[name] = info["version"]
                if info.get("dependencies"):
                    walk(info["dependencies"])
        walk(data["dependencies"])
    return pkgs


def parse_yaml_ish(text, name_ver_pattern):
    # Generic fallback for yaml/toml-ish lockfiles (yarn.lock, poetry.lock, Cargo.lock)
    pkgs = {}
    for m in re.finditer(name_ver_pattern, text, re.MULTILINE):
        name, ver = m.group(1), m.group(2)
        pkgs[name] = ver
    return pkgs


def parse_pnpm_lock(text):
    # pnpm-lock.yaml has changed shape across lockfileVersions — handle both:
    #  - modern (6.0+/9.0, pnpm 8+): version is embedded in the packages: map key,
    #    e.g. "  chalk@6.0.0:" or "  '@scope/name@1.2.3':" — no separate version: line.
    #  - legacy (<6.0): a separate nested `version:` line follows the name line.
    # entries are blank-line-separated, so a blank line must not end the block.
    # Take the last match, not the first: some pnpm/corepack setups prepend a
    # self-management lockfile document ahead of the real project one in the
    # same file, and the trailing document is the authoritative project state.
    matches = list(re.finditer(r'^packages:\s*\n((?:(?:[ \t].*)?\n)*)', text, re.MULTILINE))
    block = matches[-1].group(1) if matches else ""
    pkgs = {}
    for m in re.finditer(r"^\s{2}'?((?:@[^/'\s]+/)?[^\s@']+)@([^\s':()]+)'?:", block, re.MULTILINE):
        pkgs[m.group(1)] = m.group(2)
    if not pkgs:
        for m in re.finditer(r"^\s{2}/?((?:@[^/\s]+/)?[^\s@:]+)[^\n:]*:\s*\n(?:.*\n)*?\s*version:\s*([\w.\-+]+)", block, re.MULTILINE):
            pkgs[m.group(1)] = m.group(2)
    return pkgs


PATTERNS = {
    "yarn.lock": r'^"?([^@"\s]+)@[^\n]*:\s*\n(?:.*\n)*?\s*version\s+"?([\w.\-+]+)"?',
    "cargo.lock": r'name\s*=\s*"([^"]+)"\s*\nversion\s*=\s*"([^"]+)"',
    "poetry.lock": r'name\s*=\s*"([^"]+)"\s*\nversion\s*=\s*"([^"]+)"',
    "gemfile.lock": r'^\s{4}([A-Za-z0-9_.\-]+)\s+\(([\d.]+[\w.\-]*)\)',
    "composer.lock": r'"name":\s*"([^"]+)"[^}]*?"version":\s*"([^"]+)"',
    "go.sum": r'^(\S+)\s+v([\w.\-+]+)/go\.mod$',
}


def parse_lockfile(path):
    p = Path(path)
    text = p.read_text(errors="ignore")
    name = p.name.lower()
    if name.endswith("package-lock.json") or (text.lstrip().startswith("{") and '"lockfileVersion"' in text[:2000]):
        try:
            pkgs = parse_npm_lock(text)
            if pkgs:
                return pkgs
        except Exception:
            pass
    if name.endswith("pnpm-lock.yaml"):
        pkgs = parse_pnpm_lock(text)
        if pkgs:
            return pkgs
    for key, pattern in PATTERNS.items():
        if name == key or name.endswith(key):
            pkgs = parse_yaml_ish(text, pattern)
            if pkgs:
                return pkgs
    # last resort: generic name==version / name@version scan
    generic = {}
    for m in re.finditer(r'([A-Za-z0-9_.\-/]+)[@=]v?([\d]+\.[\d]+(?:\.[\d]+)?[\w.\-+]*)', text):
        generic[m.group(1)] = m.group(2)
    return generic


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--old", required=True)
    ap.add_argument("--new", required=True)
    args = ap.parse_args()

    old = parse_lockfile(args.old)
    new = parse_lockfile(args.new)

    if not old or not new:
        print(json.dumps({
            "error": "Could not confidently parse one or both lockfiles with the built-in patterns. "
                     "Fall back to `git diff` on the lockfile directly and read it manually — "
                     "still worth doing, just without this script's summarization.",
        }, indent=2))
        sys.exit(0)

    added = [{"name": n, "version": v} for n, v in new.items() if n not in old]
    removed = [{"name": n, "version": v} for n, v in old.items() if n not in new]
    changed = [{"name": n, "old_version": old[n], "new_version": new[n]}
               for n in old if n in new and old[n] != new[n]]

    print(json.dumps({
        "added": sorted(added, key=lambda x: x["name"]),
        "removed": sorted(removed, key=lambda x: x["name"]),
        "changed": sorted(changed, key=lambda x: x["name"]),
        "summary": {"added": len(added), "removed": len(removed), "changed": len(changed)},
    }, indent=2))


if __name__ == "__main__":
    main()


