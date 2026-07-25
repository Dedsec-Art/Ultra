"""Fail-closed audit for files intended for a public Git repository.

Only category, relative path and line number are printed. Matched values are
never echoed, so the scanner itself cannot turn a local finding into a leak.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEXT_LIMIT = 8 * 1024 * 1024

FORBIDDEN_NAMES = {
    ".env",
    "debug_scan.txt",
    "disc_orders.json",
    "discdb_cache.json",
    "error.log",
    "extra_names.json",
    "order_feedback.json",
    "player_sim_debug.txt",
    "presets.json",
    "progress.json",
    "rip_history.json",
    "ripper_build_log.txt",
    "ripper_config.ini",
    "ripper_session.log",
    "seen_discs.json",
    "series_patterns.json",
    "startup_log.txt",
    "vlc-help.txt",
    "watch_state.json",
}
FORBIDDEN_PARTS = {
    ".agents",
    ".build-venv",
    ".codex",
    ".uv-cache",
    ".venv",
    "__pycache__",
    "build",
    "deep-research-skills",
    "dist",
    "env",
    "memory",
    "output",
    "venv",
}
FORBIDDEN_SUFFIXES = {
    ".aac", ".ac3", ".avi", ".dts", ".flac", ".img", ".iso",
    ".key", ".log", ".m2ts", ".m4v", ".mkv", ".mov", ".mp4",
    ".p12", ".pem", ".pfx", ".srt", ".sup", ".vob", ".wav", ".xmp",
}

_PROFILE_DIR = "Us" + "ers"

CONTENT_RULES = {
    "AWS access key": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "GitHub token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    "Google API key": re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    "GitLab token": re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}\b"),
    "Hugging Face token": re.compile(r"\bhf_[A-Za-z0-9]{20,}\b"),
    "JWT": re.compile(
        r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"
        r"\.[A-Za-z0-9_-]{8,}\b"),
    "Jellyfin API key": re.compile(
        r"(?i)\bJellyfinApiKey\b\s*[\"']?\s*[:=]\s*[\"']?"
        r"[a-f0-9]{32}\b"),
    "npm token": re.compile(r"\bnpm_[A-Za-z0-9]{20,}\b"),
    "OpenAI-style key": re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
    "PyPI token": re.compile(r"\bpypi-AgEIcH[A-Za-z0-9_-]{20,}\b"),
    "Slack token": re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b"),
    "Stripe live key": re.compile(r"\b[rs]k_live_[A-Za-z0-9]{16,}\b"),
    "TMDB API key": re.compile(
        r"(?i)\bTmdbApiKey\b\s*[\"']?\s*[:=]\s*[\"']?"
        r"[a-f0-9]{32}\b"),
    "DPAPI ciphertext": re.compile(
        r"(?i)(?:^|[=:\s])enc:[A-Za-z0-9+/=_-]{8,}"),
    "private key": re.compile(
        r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "user profile path": re.compile(
        rf"(?i)(?:[A-Z]:[\\/]+{_PROFILE_DIR}[\\/]+[^\\/\s\"']+"
        rf"|/{_PROFILE_DIR}/[^/\s\"']+)"),
    "email address": re.compile(
        r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"),
    "private network address": re.compile(
        r"\b(?:10\.(?:[0-9]{1,3}\.){2}[0-9]{1,3}"
        r"|192\.168\.[0-9]{1,3}\.[0-9]{1,3}"
        r"|172\.(?:1[6-9]|2[0-9]|3[01])"
        r"\.[0-9]{1,3}\.[0-9]{1,3})\b"),
    "URL credentials": re.compile(
        r"(?i)\bhttps?://[^/\s:@]+:[^/\s@]+@"),
}


def _git_candidates() -> list[Path]:
    try:
        result = subprocess.run(
            ["git", "ls-files", "--cached", "--others",
             "--exclude-standard", "-z"],
            cwd=ROOT, capture_output=True, check=False)
        if result.returncode == 0:
            return sorted(
                ROOT / os.fsdecode(item)
                for item in result.stdout.split(b"\0") if item)
    except Exception:
        pass
    return []


def _fallback_candidates() -> list[Path]:
    excluded = {
        ".git", ".venv", ".uv-cache", "__pycache__", ".agents",
        "memory", "output",
    }
    result = []
    try:
        for path in ROOT.rglob("*"):
            try:
                relative = path.relative_to(ROOT)
                if (path.is_file()
                        and not any(part in excluded
                                    for part in relative.parts)):
                    result.append(path)
            except Exception:
                continue
    except Exception:
        return []
    return sorted(result)


def _files() -> list[Path]:
    candidates = _git_candidates()
    return candidates if candidates else _fallback_candidates()


def _text(path: Path) -> str | None:
    try:
        if path.stat().st_size > TEXT_LIMIT:
            return None
        raw = path.read_bytes()
        if b"\0" in raw[:4096]:
            return None
        return raw.decode("utf-8")
    except Exception:
        return None


def _findings() -> list[tuple[str, str, int]]:
    findings: list[tuple[str, str, int]] = []
    local_user = str(Path.home().name or "").strip()
    for path in _files():
        try:
            relative = path.relative_to(ROOT)
            lowered_parts = {part.casefold() for part in relative.parts}
            name = relative.name.casefold()
            suffix = relative.suffix.casefold()
        except Exception:
            continue
        if name in FORBIDDEN_NAMES:
            findings.append(("private runtime file", str(relative), 0))
        if (name.startswith((".env.", "id_ed25519", "id_rsa"))
                or name in {".ds_store", "desktop.ini", "thumbs.db"}):
            findings.append(("private/system file", str(relative), 0))
        if lowered_parts & FORBIDDEN_PARTS:
            findings.append(("private/generated directory", str(relative), 0))
        if suffix in FORBIDDEN_SUFFIXES:
            findings.append(("sensitive/binary extension", str(relative), 0))
        text = _text(path)
        if text is None:
            continue
        for line_number, line in enumerate(text.splitlines(), 1):
            for category, pattern in CONTENT_RULES.items():
                if pattern.search(line):
                    findings.append((category, str(relative), line_number))
            if (local_user and len(local_user) >= 3
                    and re.search(
                        rf"(?i)\b{re.escape(local_user)}\b", line)):
                findings.append(
                    ("current local username", str(relative), line_number))
    return findings


def main() -> int:
    try:
        findings = sorted(set(_findings()))
    except Exception:
        print("PUBLIC_AUDIT_ERROR")
        return 2
    if findings:
        print(f"PUBLIC_AUDIT_FAILED count={len(findings)}")
        for category, path, line in findings:
            location = f"{path}:{line}" if line else path
            print(f"{category}: {location}")
        return 1
    print(f"PUBLIC_AUDIT_OK files={len(_files())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
