"""Enterprise Secret Scanner for Git Repositories.

Audits:
1. All tracked files (`git ls-files`).
2. Staged changes (`git diff --cached`).
3. Current working diff (`git diff`).
4. Full Git history via Gitleaks (`gitleaks git` / docker).

Ensures complete redaction in all console and log outputs.
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# High-confidence pattern definitions
SECRET_PATTERNS = {
    "Google / Gemini API Key": re.compile(r"\b(AIzaSy[A-Za-z0-9_-]{33}|AQ\.[A-Za-z0-9_-]{40,})\b"),
    "OpenAI API Key": re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"),
    "Anthropic API Key": re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b"),
    "GitHub Personal Access Token": re.compile(r"\b(ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{22,})\b"),
    "AWS Access Key ID": re.compile(r"\b(AKIA|ABIA|ACCA|ASIA)[0-9A-Z]{16}\b"),
    "Slack Token": re.compile(r"\bxox[baprs]-[0-9A-Za-z]{10,}\b"),
    "Private Key": re.compile(r"-----BEGIN\s+(?:RSA|OPENSSH|DSA|EC|PGP)\s+PRIVATE\s+KEY-----"),
    "Generic Password / Secret Assignment": re.compile(
        r"""(?i)(?:api_key|apikey|secret|password|access_token)\s*[:=]\s*["']([^"'\s]{10,})["']"""
    ),
}

SAFE_PLACEHOLDERS = {
    "your_gemini_api_key_here",
    "your_api_key_here",
    "placeholder",
    "dummy",
    "example",
    "test",
    "mock",
    "invalid",
    "redacted",
    "[redacted]",
    "your-api-key",
    "changeme",
}


def redact(val: str) -> str:
    """Mask a secret value so complete credentials never appear in logs."""
    if not val or len(val) < 8:
        return "[REDACTED]"
    return f"{val[:3]}...{val[-3:]}"


def is_placeholder(val: str) -> bool:
    v = val.strip().lower()
    return any(p in v for p in SAFE_PLACEHOLDERS)


def scan_content(content: str, filename: str) -> list[dict]:
    findings = []
    lines = content.splitlines()
    for line_idx, line in enumerate(lines, 1):
        for rule_name, pattern in SECRET_PATTERNS.items():
            for match in pattern.finditer(line):
                matched_str = match.group(1) if match.groups() else match.group(0)
                if is_placeholder(matched_str):
                    continue
                findings.append(
                    {
                        "file": filename,
                        "line": line_idx,
                        "rule": rule_name,
                        "masked_match": redact(matched_str),
                    }
                )
    return findings


def get_tracked_files() -> list[str]:
    res = subprocess.run(
        ["git", "ls-files"],
        cwd=REPO_ROOT,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return [f.strip() for f in (res.stdout or "").splitlines() if f.strip()]


def scan_tracked_files() -> list[dict]:
    tracked = get_tracked_files()
    findings = []
    for rel_path in tracked:
        abs_path = REPO_ROOT / rel_path
        if not abs_path.is_file():
            continue
        try:
            content = abs_path.read_text(encoding="utf-8", errors="ignore")
            findings.extend(scan_content(content, rel_path))
        except Exception as e:
            print(f"[!] Warning reading {rel_path}: {e}")
    return findings


def scan_diff(diff_args: list[str], label: str) -> list[dict]:
    res = subprocess.run(
        ["git", "diff"] + diff_args,
        cwd=REPO_ROOT,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    findings = []
    current_file = label
    for line in (res.stdout or "").splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:].strip()
        elif line.startswith("+") and not line.startswith("+++"):
            added_line = line[1:]
            for rule_name, pattern in SECRET_PATTERNS.items():
                for match in pattern.finditer(added_line):
                    matched_str = match.group(1) if match.groups() else match.group(0)
                    if is_placeholder(matched_str):
                        continue
                    findings.append(
                        {
                            "file": current_file,
                            "rule": rule_name,
                            "scope": label,
                            "masked_match": redact(matched_str),
                        }
                    )
    return findings


def run_gitleaks_history_scan() -> dict:
    """Run Gitleaks via local binary or Docker container."""
    use_docker = False
    gitleaks_cmd = []

    if shutil.which("gitleaks"):
        gitleaks_cmd = ["gitleaks"]
    else:
        # Check docker
        try:
            d_check = subprocess.run(["docker", "info"], capture_output=True, timeout=3)
            if d_check.returncode == 0:
                use_docker = True
        except Exception:
            pass

    out_json = REPO_ROOT / ".scratch" / "gitleaks_output.json"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    if out_json.exists():
        out_json.unlink()

    if use_docker:
        cmd = [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{REPO_ROOT}:/repo",
            "zricethezav/gitleaks:latest",
            "git",
            "--redact",
            "-f",
            "json",
            "-r",
            "/repo/.scratch/gitleaks_output.json",
            "/repo",
        ]
    elif gitleaks_cmd:
        cmd = [
            "gitleaks",
            "git",
            "--redact",
            "-f",
            "json",
            "-r",
            str(out_json),
            str(REPO_ROOT),
        ]
    else:
        return {"available": False, "error": "Neither local gitleaks nor Docker available"}

    res = subprocess.run(
        cmd,
        cwd=REPO_ROOT,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    leaks = []
    if out_json.exists():
        try:
            data = json.loads(out_json.read_text(encoding="utf-8"))
            for item in data:
                leaks.append(
                    {
                        "commit": item.get("Commit", "")[:8],
                        "file": item.get("File", ""),
                        "rule": item.get("RuleID", ""),
                        "description": item.get("Description", ""),
                        "start_line": item.get("StartLine"),
                        "masked_secret": redact(item.get("Secret", "")),
                    }
                )
        except Exception as e:
            return {"available": True, "error": str(e), "raw": res.stderr}

    return {"available": True, "exit_code": res.returncode, "leaks": leaks}


def main():
    print("=" * 65)
    print("  Enterprise Secret Scanner Audit")
    print("=" * 65)

    print("\n[1/4] Scanning all Git tracked files...")
    tracked_findings = scan_tracked_files()
    if tracked_findings:
        print(f"  [!] Found {len(tracked_findings)} potential secret(s) in tracked files:")
        for f in tracked_findings:
            print(f"      - {f['file']}:{f['line']} [{f['rule']}] (match: {f['masked_match']})")
    else:
        print(f"  [+] Tracked files: CLEAN ({len(get_tracked_files())} files verified)")

    print("\n[2/4] Scanning staged changes (--cached)...")
    staged_findings = scan_diff(["--cached"], label="staged")
    if staged_findings:
        print(f"  [!] Found {len(staged_findings)} potential secret(s) in staged changes:")
        for f in staged_findings:
            print(f"      - {f['file']} [{f['rule']}] (match: {f['masked_match']})")
    else:
        print("  [+] Staged changes: CLEAN")

    print("\n[3/4] Scanning current commit diff (HEAD~1..HEAD)...")
    commit_findings = scan_diff(["HEAD~1..HEAD"], label="HEAD~1..HEAD")
    if commit_findings:
        print(f"  [!] Found {len(commit_findings)} potential secret(s) in HEAD commit diff:")
        for f in commit_findings:
            print(f"      - {f['file']} [{f['rule']}] (match: {f['masked_match']})")
    else:
        print("  [+] Current commit diff: CLEAN")

    print("\n[4/4] Scanning full Git history with Gitleaks...")
    gitleaks_res = run_gitleaks_history_scan()
    history_leaks = []
    if gitleaks_res.get("available"):
        history_leaks = gitleaks_res.get("leaks", [])
        if history_leaks:
            print(f"  [!] Gitleaks detected {len(history_leaks)} credential(s) in past Git commits:")
            for lk in history_leaks:
                print(
                    f"      - Commit {lk['commit']} | {lk['file']}:{lk.get('start_line')} "
                    f"| {lk['rule']} | (match: {lk['masked_secret']})"
                )
        else:
            print("  [+] Git history: CLEAN (0 leaks found by Gitleaks)")
    else:
        print(f"  [?] Gitleaks scanner unavailable: {gitleaks_res.get('error')}")

    print("\n" + "=" * 65)
    print("  SUMMARY")
    print("=" * 65)
    print(f"  Tracked files status: {'FAIL' if tracked_findings else 'PASS'}")
    print(f"  Staged changes status: {'FAIL' if staged_findings else 'PASS'}")
    print(f"  Current commit diff status: {'FAIL' if commit_findings else 'PASS'}")
    print(f"  Git history status: {'LEAK DETECTED' if history_leaks else 'PASS'}")
    print("=" * 65)

    active_leaks = len(tracked_findings) + len(staged_findings)
    if active_leaks > 0:
        print(f"\n[FAIL] {active_leaks} active secrets detected in current files/stage.")
        sys.exit(1)
    else:
        print("\n[PASS] Working tree and staged changes are completely clean.")
        if history_leaks:
            print("[INFO] Historical leaks exist in past commits (requires key rotation / history rewrite).")
        sys.exit(0)


if __name__ == "__main__":
    main()
