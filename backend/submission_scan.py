"""Local working-tree and Git index audit. Never print matching secret values."""
import os
import re
import subprocess
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = {".git", ".venv", "__pycache__", ".pytest_cache", "node_modules", "dist"}
PRIVATE = re.compile(
    r"(^|/)(artifacts|backups|\.venv|node_modules|dist|__pycache__)/|(^|/)\.env(?!\.example$)"
    r"|\.(sqlite\w*|db)(?:-\w+)?$|\.(faiss|gguf|safetensors|pth|pt|model|onnx|ckpt|bin|pem|key|p12|pdf|mp4|mov|webm|mkv)$",re.I)
TEMP = re.compile(r"(\.(log|tmp|bak|swp|pyc|old|orig|rej|part|crdownload)|~|\.DS_Store|Thumbs\.db)$",re.I)
RULES = {
    "provider credential": r"AIza[\w-]{35}|sk-[\w-]{24,}|gh[pousr]_[\w]{30,}|github_pat_[\w]{35,}|hf_[\w]{30,}|AKIA[A-Z0-9]{16}|xox[baprs]-[\w-]{15,}",
    "private key": r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----",
    "bearer": r"(?i)\bbearer\s+[a-z0-9_.~-]{16,}",
    "literal credential": r"""(?i)\b\w*(?:secret|password|passwd|api_key|apikey|access_token|auth_token|token)\b["']?[ \t]*[:=][ \t]*["']?[a-z0-9_+./=-]{12,}(?![\w.(])""",
    "credential URL": r"(?i)://[^\s/:]+:[^\s/@]+@",
    "JWT": r"eyJ[\w-]{12,}\.[\w-]{12,}\.[\w-]{12,}",
}


def git(*args: str) -> bytes:
    return subprocess.check_output(["git",*args],cwd=ROOT)


def main() -> None:
    tracked = set(git("ls-files","-z").decode().strip("\0").split("\0"))
    changed = set(git("-c","core.safecrlf=false","diff","--name-only","-z").decode().split("\0"))
    paths = set(tracked)
    leftovers = []
    for folder, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP and (Path(folder)/d) != ROOT/"artifacts/e5"]
        for name in files:
            path = (Path(folder)/name).relative_to(ROOT).as_posix()
            if TEMP.search(path) or path.startswith("artifacts/") and name.endswith(".jsonl"):
                leftovers.append(path)
            if not path.startswith(("artifacts/","backups/")) and not PRIVATE.search(path):
                paths.add(path)
    problems = []
    checked = 0
    for path in sorted(paths):
        if PRIVATE.search(path) or TEMP.search(path):
            problems.append(("restricted Git path",path))
            continue
        source = ROOT/path
        if not source.is_file():
            problems.append(("missing file",path))
            continue
        contents = {source.read_bytes()}
        if path in tracked and path in changed:
            contents.add(git("show",":"+path))
        for blob in contents:
            text = blob.decode("utf-8-sig",errors="replace")
            for name, rule in RULES.items():
                for match in re.finditer(rule,text):
                    if (path=="backend/tests/test_phase2.py" and name=="literal credential"
                            and sha256(match[0].split('"')[-1].encode()).hexdigest()
                            == "00db1ddb3295892e9fd365a5b15712543df42f330bebec0b9929f4ddb1e4036d"):
                        continue  # Known synthetic exception-redaction sentinel.
                    problems.append((name,path,text.count("\n",0,match.start())+1))
        checked += 1
    probes = [".env",".env.local","artifacts/fixtures.real.sqlite3","artifacts/fixtures.real.faiss",
              "artifacts/e5/model.safetensors","test.sqlite3-wal","other/index.faiss",
              "model.safetensors","weights.pt","pytorch_model.bin","local.gguf","demo.mp4"]
    ignored = set(git("check-ignore","--",*probes,".env.example").decode().splitlines())
    if ignored != set(probes):
        problems.append(("ignore rule mismatch",sorted(ignored.symmetric_difference(probes))))
    print(f"Scanned {checked} project files including Git index versions. {len(probes)} ignore probes.")
    print("Local leftovers outside submission:",", ".join(sorted(leftovers)) or "none")
    for problem in problems:
        print(*problem)
    if problems:
        raise SystemExit("Review findings before submission")
    print("PASS: no credential pattern matches, tracked restricted files or ignore gaps")


if __name__=="__main__":
    main()
