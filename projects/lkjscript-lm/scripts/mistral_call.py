#!/usr/bin/env python3
"""Helper to invoke Mistral AI models via the `pi` CLI and log exact usage."""
import argparse
import datetime
import json
import os
import subprocess
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Local, untracked defaults; override with LKJLM_MISTRAL_USAGE_LOG / LKJLM_PI_SESSIONS.
USAGE_LOG = os.environ.get("LKJLM_MISTRAL_USAGE_LOG", os.path.join(PROJECT_ROOT, ".cache", "mistral-usage.md"))
SESSION_DIR = os.environ.get("LKJLM_PI_SESSIONS", os.path.join(PROJECT_ROOT, ".cache", "pi-sessions"))


def next_call_index() -> int:
    if not os.path.exists(USAGE_LOG):
        return 1
    n = 0
    with open(USAGE_LOG, "r", encoding="utf-8") as f:
        for line in f:
            if line.startswith("| ") and not line.startswith("| #") and not line.startswith("|---"):
                n += 1
    return n + 1


def extract_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "text":
                    parts.append(block.get("text", ""))
                elif block.get("type") == "thinking":
                    pass
        return "\n".join(parts)
    return str(content)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="mistral/mistral-large-4")
    p.add_argument("--thinking", default="high")
    p.add_argument("--purpose", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--prompt-file", help="Read prompt from file")
    p.add_argument("--prompt", help="Inline prompt text")
    p.add_argument("--system", help="Optional system prompt override")
    args = p.parse_args()

    if args.prompt_file:
        with open(args.prompt_file, "r", encoding="utf-8") as f:
            prompt = f.read()
    elif args.prompt:
        prompt = args.prompt
    else:
        prompt = sys.stdin.read()

    os.makedirs(SESSION_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)

    cmd = [
        "pi", "-p",
        "--model", args.model,
        "--no-tools",
        "--no-extensions",
        "--no-mcp",
        "--no-skills",
        "--no-prompt-templates",
        "--no-context-files",
        "--mode", "json",
        "--session-dir", SESSION_DIR,
    ]
    if args.thinking and args.thinking != "none":
        cmd += ["--thinking", args.thinking]
    if args.system:
        cmd += ["--system-prompt", args.system]
    cmd += ["--", prompt]

    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    raw_out = args.out + ".jsonl"
    status = "ok"
    in_tok = out_tok = tot_tok = 0
    dur_ms = 0
    answer = ""

    with open(raw_out, "wb") as rf:
        proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=rf, stderr=subprocess.PIPE)

    if proc.returncode != 0:
        status = f"err({proc.returncode})"

    try:
        with open(raw_out, "r", encoding="utf-8", errors="replace") as rf:
            for line in rf:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if obj.get("type") == "turn_end" and isinstance(obj.get("message"), dict):
                    msg = obj["message"]
                    u = msg.get("usage") or {}
                    in_tok += int(u.get("input", 0) or 0)
                    out_tok += int(u.get("output", 0) or 0)
                    tot_tok += int(u.get("totalTokens", 0) or 0)
                    dur_ms += int(msg.get("durationMs", 0) or 0)
                    txt = extract_text(msg.get("content"))
                    if txt:
                        answer = txt
                    if msg.get("stopReason") == "error":
                        status = "api_error"
    except Exception as e:
        status = f"parse_err({e})"

    with open(args.out, "w", encoding="utf-8") as of:
        of.write(answer)

    idx = next_call_index()
    clean_purpose = args.purpose.replace("|", "/").replace("\n", " ")
    row = f"| {idx} | {ts} | `{args.model}` | {args.thinking} | {clean_purpose} | {in_tok} | {out_tok} | {tot_tok} | {dur_ms} | {status} |\n"
    os.makedirs(os.path.dirname(USAGE_LOG), exist_ok=True)
    with open(USAGE_LOG, "a", encoding="utf-8") as uf:
        uf.write(row)

    print(f"[mistral #{idx}] {args.model} ({args.thinking}) -> {status} | in={in_tok} out={out_tok} total={tot_tok} dur={dur_ms}ms | saved={args.out}")
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr.decode("utf-8", errors="replace")[:1000] + "\n")
        sys.exit(proc.returncode)


if __name__ == "__main__":
    main()
