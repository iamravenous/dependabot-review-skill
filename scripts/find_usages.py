#!/usr/bin/env python3
"""
Find where a package (and, optionally, specific symbols from its changelog) is
actually used in this codebase. This is the tool for step 5 of the skill's
workflow: turning "the changelog says function X changed" into "here are the
14 files that call X, go read them."

Usage:
    # Find all import/require sites of a package:
    python3 find_usages.py --package requests --root .

    # Also find call-sites of specific symbols that the changelog flagged as
    # changed/removed/renamed (space or comma separated):
    python3 find_usages.py --package lodash --symbols "debounce,throttle" --root .

    # Include test files explicitly in the summary (they're included by default,
    # this just labels them separately in the output):
    python3 find_usages.py --package express --root . --label-tests

Requires ripgrep (`rg`) if available for speed; falls back to a pure-Python
walk + regex search if `rg` is not on PATH. This is not just a speed tradeoff:
the rg path does a raw substring/regex search of the package name anywhere in
a file (a superset, including comments/strings), while the Python fallback is
anchored to IMPORT_PATTERNS_TEMPLATE and can miss real imports the templates
don't cover. Output is JSON on stdout:
  {
    "package": "...",
    "import_sites": [{"file": ..., "line": N, "text": "..."}, ...],
    "symbol_sites": {"symbolName": [{"file":..., "line":..., "text":...}, ...]},
    "test_files_touched": [...],
    "summary": {"import_site_count": N, "distinct_files": N}
  }
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

IGNORE_DIRS = {".git", "node_modules", "vendor", "dist", "build", ".venv", "venv",
                "__pycache__", "target", ".next", ".tox", "site-packages"}

IMPORT_PATTERNS_TEMPLATE = [
    r'require\(\s*["\']{pkg}["\']',              # Node require
    r'require\s+["\']{pkg}["\']',                 # Ruby require (no parens)
    r'from\s+["\']{pkg}["\']',                    # ES import ... from 'pkg'
    r'import\s+["\']{pkg}["\']',                  # ES import 'pkg'
    r'from\s+{pymod}\s+import',                   # Python: from pkg import x
    r'^\s*import\s+{pymod}\b',                    # Python: import pkg
    r'"{pkg}"',                                    # go.mod style import path fragment
    r'{pkg}::',                                    # Rust use pkg::x
    r'use\s+{pkg}',                                 # Rust/PHP use
    r'using\s+{pkg}',                               # C#/.NET using
]


def is_ignored(path):
    return any(part in IGNORE_DIRS for part in path.parts)


def build_patterns(pkg):
    pymod = re.escape(pkg.split("/")[-1].replace("-", "_"))
    pkg_esc = re.escape(pkg)
    return [re.compile(p.format(pkg=pkg_esc, pymod=pymod)) for p in IMPORT_PATTERNS_TEMPLATE]


def rg_available():
    return shutil.which("rg") is not None


def search_with_rg(root, pattern):
    try:
        out = subprocess.run(
            ["rg", "-n", "--no-heading", "-e", pattern, root],
            capture_output=True, text=True, timeout=60
        )
        hits = []
        for line in out.stdout.splitlines():
            parts = line.split(":", 2)
            if len(parts) == 3:
                f, ln, text = parts
                if not is_ignored(Path(f)):
                    hits.append({"file": f, "line": int(ln), "text": text.strip()[:200]})
        return hits
    except Exception:
        return None


def search_with_python(root, patterns):
    hits = []
    root_path = Path(root)
    for path in root_path.rglob("*"):
        if path.is_dir() or is_ignored(path.relative_to(root_path)):
            continue
        if path.suffix not in {".js", ".jsx", ".ts", ".tsx", ".py", ".go", ".rs",
                                 ".rb", ".php", ".java", ".kt", ".gradle", ".cs", ".fs",
                                 "", ".mod"}:
            continue
        try:
            text = path.read_text(errors="ignore")
        except Exception:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            for pat in patterns:
                if pat.search(line):
                    hits.append({"file": str(path), "line": i, "text": line.strip()[:200]})
                    break
    return hits


def find_import_sites(pkg, root):
    if rg_available():
        pymod = pkg.split("/")[-1].replace("-", "_")
        combined = "|".join(re.escape(p) for p in {pkg, pymod})
        hits = search_with_rg(root, combined)
        if hits is not None:
            return hits
    return search_with_python(root, build_patterns(pkg))


def find_symbol_sites(symbol, root):
    pattern = r'\b' + re.escape(symbol) + r'\b'
    if rg_available():
        hits = search_with_rg(root, pattern)
        if hits is not None:
            return hits
    return search_with_python(root, [re.compile(pattern)])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--package", required=True, help="Package/module name as imported in code (not necessarily the registry name — e.g. registry 'python-dateutil' imports as 'dateutil')")
    ap.add_argument("--symbols", default="", help="Comma or space separated list of specific symbols/functions to also search for")
    ap.add_argument("--root", default=".", help="Repo root to search")
    ap.add_argument("--label-tests", action="store_true", help="Break out test files separately in output")
    args = ap.parse_args()

    import_sites = find_import_sites(args.package, args.root)
    symbols = [s for s in re.split(r"[,\s]+", args.symbols) if s]
    symbol_sites = {s: find_symbol_sites(s, args.root) for s in symbols}

    all_files = {h["file"] for h in import_sites}
    for hits in symbol_sites.values():
        all_files.update(h["file"] for h in hits)

    test_files = sorted(f for f in all_files if re.search(r'(test|spec|__tests__)', f, re.I))

    result = {
        "package": args.package,
        "import_sites": sorted(import_sites, key=lambda h: h["file"]),
        "symbol_sites": {s: sorted(hits, key=lambda h: h["file"]) for s, hits in symbol_sites.items()},
        "test_files_touched": test_files if args.label_tests else None,
        "summary": {
            "import_site_count": len(import_sites),
            "distinct_files": len(all_files),
            "symbols_searched": symbols,
        },
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
