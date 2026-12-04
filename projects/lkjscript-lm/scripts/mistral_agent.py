#!/usr/bin/env python3
"""Run Mistral AI models via `pi` in coding-agent, reviewer, or ask mode,
with per-task session dirs, parallel-safe usage logging, and quota detection."""
import argparse
import datetime
import fcntl
import json
import os
import subprocess
import sys
import time

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Local, untracked default; override with LKJLM_MISTRAL_USAGE_LOG.
USAGE_LOG = os.environ.get("LKJLM_MISTRAL_USAGE_LOG", os.path.join(REPO_ROOT, ".cache", "mistral-usage.md"))
DEFAULT_SESSION_ROOT = os.path.join(REPO_ROOT, ".cache", "pi-sessions")


def extract_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "\n".join(parts)
    return str(content)


def append_usage_row(ts, model, thinking, purpose, in_tok, out_tok, tot_tok, dur_ms, status):
    os.makedirs(os.path.dirname(USAGE_LOG), exist_ok=True)
    lock_path = USAGE_LOG + ".lock"
    with open(lock_path, "w", encoding="utf-8") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        n = 0
        if os.path.exists(USAGE_LOG):
            with open(USAGE_LOG, "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("| ") and not line.startswith("| #") and not line.startswith("|---"):
                        n += 1
        idx = n + 1
        clean_purpose = purpose.replace("|", "/").replace("\n", " ").replace("\r", " ").strip()
        clean_status = status.replace("|", "/").replace("\n", " ").replace("\r", " ").strip()[:160]
        row = (
            f"| {idx} | {ts} | `{model}` | {thinking} | {clean_purpose} | "
            f"{in_tok} | {out_tok} | {tot_tok} | {dur_ms} | {clean_status} |\n"
        )
        with open(USAGE_LOG, "a", encoding="utf-8") as uf:
            uf.write(row)
        fcntl.flock(lf.fileno(), fcntl.LOCK_UN)
    return idx


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--task", required=True, help="Short task slug (used for per-task session dir)")
    p.add_argument("--model", required=True, help="Mistral model ID, e.g. mistral/devstral-2512")
    p.add_argument("--thinking", default="none", help="Thinking level: none|off|low|medium|high")
    p.add_argument("--role", choices=["agent", "review", "ask"], default="agent")
    p.add_argument("--cwd", default=REPO_ROOT, help="Working directory (git worktree) for the agent")
    p.add_argument("--purpose", required=True, help="Description logged to mistral-usage.md")
    p.add_argument("--out", required=True, help="Path to write final assistant text response")
    p.add_argument("--prompt-file", help="Read prompt from file")
    p.add_argument("--prompt", help="Inline prompt text")
    p.add_argument("--append-system", help="Optional extra system instructions")
    p.add_argument("--timeout", type=int, default=900, help="Subprocess timeout in seconds")
    args = p.parse_args()

    if args.prompt_file:
        with open(args.prompt_file, "r", encoding="utf-8") as f:
            prompt = f.read()
    elif args.prompt:
        prompt = args.prompt
    else:
        prompt = sys.stdin.read()

    session_dir = os.path.join(DEFAULT_SESSION_ROOT, args.task)
    os.makedirs(session_dir, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)

    cmd = [
        "pi", "-p",
        "--model", args.model,
        "--no-extensions",
        "--no-mcp",
        "--no-skills",
        "--no-prompt-templates",
        "--no-context-files",
        "--mode", "json",
        "--session-dir", session_dir,
    ]
    if args.role == "agent":
        cmd += ["--tools", "read,bash,edit,write,grep,find,ls"]
    elif args.role == "review":
        cmd += ["--tools", "read,grep,find,ls"]
    else:
        cmd += ["--no-tools"]

    if args.thinking and args.thinking not in ("none", "off"):
        cmd += ["--thinking", args.thinking]
    if args.append_system:
        cmd += ["--append-system-prompt", args.append_system]
    cmd += ["--", prompt]

    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    raw_out = args.out + ".jsonl"
    err_out = args.out + ".stderr"
    status = "ok"
    in_tok = out_tok = tot_tok = 0
    dur_ms = 0
    turns = 0
    tool_calls = 0
    last_answer = ""
    error_msg = ""

    t0 = time.monotonic()
    rc = 0
    try:
        with open(raw_out, "wb") as rf, open(err_out, "wb") as ef:
            proc = subprocess.run(
                cmd,
                cwd=args.cwd,
                stdin=subprocess.DEVNULL,
                stdout=rf,
                stderr=ef,
                timeout=args.timeout,
            )
            rc = proc.returncode
    except subprocess.TimeoutExpired:
        status = f"timeout({args.timeout}s)"
        rc = 124

    wall_ms = int((time.monotonic() - t0) * 1000)
    if rc != 0 and status == "ok":
        status = f"err({rc})"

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
                etype = obj.get("type")
                if etype == "tool_execution_start":
                    tool_calls += 1
                elif etype == "turn_end" and isinstance(obj.get("message"), dict):
                    turns += 1
                    msg = obj["message"]
                    u = msg.get("usage") or {}
                    in_tok += int(u.get("input", 0) or 0)
                    out_tok += int(u.get("output", 0) or 0)
                    t_turn = int(u.get("totalTokens", 0) or 0)
                    if t_turn == 0:
                        t_turn = int(u.get("input", 0) or 0) + int(u.get("output", 0) or 0)
                    tot_tok += t_turn
                    dur_ms += int(msg.get("durationMs", 0) or 0)
                    txt = extract_text(msg.get("content"))
                    if txt.strip():
                        last_answer = txt
                    if msg.get("stopReason") == "error":
                        em = str(msg.get("errorMessage") or msg.get("error") or "api_error")
                        error_msg = em
                        low = em.lower()
                        if any(k in low for k in ("quota", "rate limit", "429", "limit exceeded", "insufficient", "capacity")):
                            status = f"QUOTA_OR_LIMIT: {em[:120]}"
                        else:
                            status = f"api_error: {em[:120]}"
    except Exception as e:
        status = f"parse_err({e})"

    if dur_ms == 0:
        dur_ms = wall_ms

    if os.path.exists(err_out):
        err_txt = open(err_out, "r", encoding="utf-8", errors="replace").read().strip()
        if err_txt and not error_msg:
            low = err_txt.lower()
            if any(k in low for k in ("quota", "rate limit", "429", "limit exceeded", "insufficient")):
                status = f"QUOTA_OR_LIMIT: {err_txt[:120]}"
            error_msg = err_txt[:400]

    with open(args.out, "w", encoding="utf-8") as of:
        of.write(last_answer)

    purpose_with_meta = f"{args.purpose} [{args.role}, {turns}t/{tool_calls}tc]"
    idx = append_usage_row(
        ts, args.model, args.thinking, purpose_with_meta, in_tok, out_tok, tot_tok, dur_ms, status
    )

    print(
        f"[mistral #{idx}] task={args.task} model={args.model} ({args.role}) -> {status} | "
        f"turns={turns} tools={tool_calls} in={in_tok} out={out_tok} total={tot_tok} "
        f"wall={wall_ms}ms | out={args.out}"
    )
    if error_msg:
        print(f"  error_detail: {error_msg}", file=sys.stderr)
    if rc != 0:
        sys.exit(rc)


if __name__ == "__main__":
    main()
