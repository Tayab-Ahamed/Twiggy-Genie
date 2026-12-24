"""Scan tracked source and Git history without printing any matched value."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path


PATTERNS = [
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b")),
    ("OpenAI-compatible API key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Vercel token", re.compile(r"\bvcp_[A-Za-z0-9]{20,}\b")),
    ("database URL with credentials", re.compile(r"postgres(?:ql)?(?:\+\w+)?://[^/\s:@]+:[^@\s]+@")),
]


def scan(text: str, source: str, findings: set[tuple[str, str]]) -> None:
    for line in text.splitlines():
        if "user:password@localhost" in line:
            continue
        for name, pattern in PATTERNS:
            if pattern.search(line):
                findings.add((source, name))


def main() -> int:
    findings: set[tuple[str, str]] = set()
    tracked = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], check=True,
                             capture_output=True).stdout.decode().split("\0")
    for name in tracked:
        if not name:
            continue
        path = Path(name)
        if path.is_file():
            scan(path.read_text(encoding="utf-8", errors="replace"), name, findings)
    history = subprocess.run(["git", "log", "--all", "-p", "--no-color"], check=True,
                             capture_output=True, text=True, errors="replace").stdout
    current = "(history)"
    for line in history.splitlines():
        if line.startswith("diff --git a/"):
            current = line.split(" b/", 1)[0][len("diff --git a/"):]
        if line.startswith("+") and not line.startswith("+++"):
            scan(line[1:], current, findings)
    env_file = Path(".env")
    if env_file.is_file():
        scan(env_file.read_text(encoding="utf-8", errors="replace"), ".env (local, not committed)", findings)
    if findings:
        print("Potential secrets found (values suppressed):")
        for source, name in sorted(findings):
            print("- " + source + ": " + name)
        return 1
    print("Secret scan passed: no configured token or credential patterns in tracked files or Git history.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
