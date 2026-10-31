import os
import re
import subprocess

SUSPECT_PATTERNS = [
    r'AIza[0-9A-Za-z-_]{35}',
    r'sk-[a-zA-Z0-9]{20,}',
    r'(?i)bearer\s+[a-zA-Z0-9\._\-]{20,}',
    r'(?i)(?:api_key|apikey|secret|password)\s*=\s*[\'"][^\'"]{8,}[\'"]'
]

safe_keywords = [
    'your_gemini_api_key_here',
    'your_api_key_here',
    'dummy',
    'fake',
    'test',
    'placeholder',
    'mock',
    'invalid',
    'empty'
]

out = subprocess.check_output(['git', 'status', '--porcelain']).decode('utf-8')
candidate_files = []
for line in out.splitlines():
    filename = line[3:].strip()
    if any(filename.startswith(p) for p in ['docs/', 'scratch/', 'strix_runs/']) or filename == '.env':
        continue
    if os.path.isfile(filename):
        candidate_files.append(filename)

print(f"Checking {len(candidate_files)} candidate files for embedded secrets...")
found = []
for f in candidate_files:
    try:
        with open(f, 'r', encoding='utf-8', errors='ignore') as fp:
            content = fp.read()
            for pat in SUSPECT_PATTERNS:
                for m in re.finditer(pat, content):
                    match_str = m.group(0)
                    if not any(k in match_str.lower() for k in safe_keywords):
                        found.append((f, match_str))
    except Exception as e:
        print(f"Error reading {f}: {e}")

if found:
    print(f"WARNING: {len(found)} potential secrets detected:")
    for f, s in found:
        print(f"  File: {f} -> Match: {s[:10]}...{s[-4:]}")
else:
    print("SUCCESS: 0 secrets detected. All candidate files are clean.")
