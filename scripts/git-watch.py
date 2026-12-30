#!/usr/bin/env python3
"""Watch PRs across all repos in $CODE_DIR.

Modes:
  git-watch          interactive live pane (default). Per-PR cockpit:
                       ↑/↓ (j/k)  move selection
                       ⏎          open PR in browser
                       c          CI checks (gh pr checks, paged)
                       v          comments / conversation (paged)
                       w          dispatch /why-failing in a new tmux window
                       f          dispatch /address-feedback in a new window
                       m          squash-merge + delete branch (confirm)
                       a          ack fresh state changes
                       q / Ctrl-C exit
                     w/f spawn an autonomous claude lane for the PR (needs tmux).
  git-watch once     one-shot render (for `watch -tcn60 git-watch once`)
  git-watch loop     auto-refresh every $GIT_WATCH_POLL seconds (no alt-screen)
  git-watch ack      mark all fresh state changes as seen

Shows your PRs with state badges: OPEN | DRAFT | MERGED | CLOSED.
When a PR's state changes between polls, it gets a green left-bar
that fades over $GIT_WATCH_NEW_WINDOW seconds.

Env:
  CODE_DIR              — repo root scan (default ~/code)
  GIT_WATCH_SINCE       — how far back for MERGED/CLOSED PRs (default "7 days ago")
  GIT_WATCH_LIMIT       — max rows printed (default 20)
  GIT_WATCH_AUTHOR      — gh --author filter (default "@me")
  GIT_WATCH_NEW_WINDOW  — seconds to mark fresh state changes (default 15)
  GIT_WATCH_BELL        — "1" to \\a on state transition (tmux pane border)
  GIT_WATCH_POLL        — seconds between gh polls in live mode (default 60)
  GIT_WATCH_STATE       — state file (default ~/.local/share/git-watch/state.json)
"""

import fcntl
import json
import os
import select
import shutil
import subprocess
import sys
import termios
import threading
import time
import tty
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from agent_paths import STATE

CODE_DIR = Path(os.environ.get("CODE_DIR", os.path.expanduser("~/code")))
SINCE = os.environ.get("GIT_WATCH_SINCE", "7 days ago")
LIMIT = int(os.environ.get("GIT_WATCH_LIMIT", "20"))
AUTHOR = os.environ.get("GIT_WATCH_AUTHOR", "@me")
NEW_WINDOW_S = int(os.environ.get("GIT_WATCH_NEW_WINDOW", "15"))
BELL = os.environ.get("GIT_WATCH_BELL", "0") == "1"
POLL_S = float(os.environ.get("GIT_WATCH_POLL", "60"))
STATE_PATH = Path(os.environ.get(
    "GIT_WATCH_STATE",
    STATE / "git-watch/state.json" if os.environ.get("AGENT_STATE_ROOT") else Path.home() / ".local/share/git-watch/state.json",
))
LOCK_PATH = STATE_PATH.with_suffix(".lock")

FRAME_S = 0.5

DIM     = "\033[2m"
BOLD    = "\033[1m"
RESET   = "\033[0m"
RED     = "\033[31m"
GREEN   = "\033[32m"
YELLOW  = "\033[33m"
CYAN    = "\033[36m"
MAGENTA = "\033[35m"

STATE_COLORS = {
    "OPEN": GREEN,
    "DRAFT": YELLOW,
    "MERGED": MAGENTA,
    "CLOSED": RED,
}

CI_BADGES = {
    "pass":    f"{GREEN}✓{RESET}",
    "fail":    f"{RED}✗{RESET}",
    "pending": f"{YELLOW}●{RESET}",
    "none":    f"{DIM}-{RESET}",
}


def run(args, cwd=None, timeout=10):
    try:
        r = subprocess.run(
            args, capture_output=True, text=True, cwd=cwd,
            check=False, timeout=timeout,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return ""
    return r.stdout if r.returncode == 0 else ""


def parse_iso(s):
    s = s.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return 0.0


def since_seconds():
    parts = SINCE.strip().split()
    if len(parts) >= 3 and parts[-1] == "ago":
        try:
            n = int(parts[0])
        except ValueError:
            return 7 * 86400
        unit = parts[1].rstrip("s")
        return n * {"hour": 3600, "day": 86400, "week": 604800}.get(unit, 86400)
    return 7 * 86400


def _ci_status(checks):
    if not checks:
        return "none"
    dominated_by_failure = False
    has_pending = False
    for c in checks:
        s = (c.get("status") or "").upper()
        conclusion = (c.get("conclusion") or "").upper()
        # StatusContext (e.g. Vercel) uses `state` instead of status/conclusion.
        state = (c.get("state") or "").upper()
        if conclusion in ("FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED") \
                or state in ("FAILURE", "ERROR"):
            dominated_by_failure = True
        elif s in ("IN_PROGRESS", "QUEUED", "PENDING", "WAITING", "REQUESTED") \
                or state in ("PENDING", "EXPECTED"):
            has_pending = True
        elif conclusion:
            if conclusion not in ("SUCCESS", "SKIPPED", "NEUTRAL"):
                has_pending = True
        elif state:
            if state != "SUCCESS":
                has_pending = True
        else:
            has_pending = True
    if dominated_by_failure:
        return "fail"
    if has_pending:
        return "pending"
    return "pass"


_PR_FIELDS = "number,title,state,isDraft,updatedAt,headRefName,url,statusCheckRollup"


def _gh_pr_list(repo, state, limit):
    text = run([
        "gh", "pr", "list",
        "--author", AUTHOR,
        "--state", state,
        "--limit", str(limit),
        "--json", _PR_FIELDS,
    ], cwd=str(repo), timeout=15)
    if not text:
        return []
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return []


def _collect_repo(repo, cutoff):
    rows = []
    # Open query has no date/limit crowding so ANY open PR surfaces, however
    # old. Recent merged/closed come from a separate "all" sweep (cutoff-gated).
    seen = set()
    prs = _gh_pr_list(repo, "open", 100) + _gh_pr_list(repo, "all", 30)
    for pr in prs:
        number = pr["number"]
        if number in seen:
            continue
        state = pr["state"]
        if pr.get("isDraft") and state == "OPEN":
            state = "DRAFT"
        updated = parse_iso(pr.get("updatedAt", ""))
        if state in ("MERGED", "CLOSED") and updated < cutoff:
            continue
        seen.add(number)
        rows.append({
            "ts": updated,
            "repo": repo.name,
            "number": number,
            "state": state,
            "ci": _ci_status(pr.get("statusCheckRollup", [])),
            "title": pr["title"],
            "branch": pr.get("headRefName", ""),
            "url": pr.get("url", ""),
        })
    return rows


def collect():
    if not CODE_DIR.is_dir():
        return []
    cutoff = time.time() - since_seconds()
    repos = [
        r for r in sorted(CODE_DIR.iterdir())
        if r.is_dir() and (r / ".git").exists()
    ]
    if not repos:
        return []

    rows = []
    with ThreadPoolExecutor(max_workers=min(8, len(repos))) as ex:
        for repo_rows in ex.map(lambda r: _collect_repo(r, cutoff), repos):
            rows.extend(repo_rows)

    state_order = {"OPEN": 0, "DRAFT": 1, "MERGED": 2, "CLOSED": 3}
    rows.sort(key=lambda r: (state_order.get(r["state"], 9), -r["ts"]))
    return rows


def load_state():
    if not STATE_PATH.exists():
        return {"pr_states": {}, "fresh": []}
    try:
        with open(STATE_PATH, "r") as f:
            d = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {"pr_states": {}, "fresh": []}
    d.setdefault("pr_states", {})
    d.setdefault("fresh", [])
    d.pop("main_heads", None)
    return d


def save_state(state):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(STATE_PATH) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, STATE_PATH)


def with_state_lock(fn):
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK_PATH, "w") as lf:
        try:
            fcntl.flock(lf, fcntl.LOCK_EX)
        except OSError:
            pass
        return fn()


def reap_merged_worktrees():
    """A PR just transitioned to MERGED — sweep merged lanes' worktrees via
    `wt-gc --reap-merged` (safety-checked: clean tree + pushed/merged; branch
    preserved; logged to ~/.claude/logs/wt-gc.log). Detached + non-blocking so
    the watch UI never stalls. No-op if wt-gc isn't installed."""
    wt_gc = shutil.which("wt-gc")
    if not wt_gc:
        return
    try:
        subprocess.Popen(
            [wt_gc, "--reap-merged", "--quiet"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        pass


def update_fresh(rows):
    now = time.time()
    newly_detected = 0
    newly_merged = 0

    def mutate():
        nonlocal newly_detected, newly_merged
        state = load_state()
        known = state["pr_states"]
        fresh = [
            f for f in state["fresh"]
            if now - float(f.get("first_seen_ts", 0)) < NEW_WINDOW_S
        ]
        fresh_keys = {(f["repo"], f["number"]) for f in fresh}

        for r in rows:
            key = f"{r['repo']}:{r['number']}"
            prev_state = known.get(key)
            current_state = r["state"]
            if prev_state is not None and prev_state != current_state:
                fk = (r["repo"], r["number"])
                if fk not in fresh_keys:
                    fresh.append({
                        "repo": r["repo"],
                        "number": r["number"],
                        "from": prev_state,
                        "to": current_state,
                        "first_seen_ts": now,
                    })
                    fresh_keys.add(fk)
                    newly_detected += 1
                    if current_state == "MERGED":
                        newly_merged += 1
            known[key] = current_state

        state["pr_states"] = known
        state["fresh"] = fresh
        save_state(state)
        return fresh

    fresh = with_state_lock(mutate)
    # Fire after the lock releases — never hold the state lock across a subprocess.
    if newly_merged > 0:
        reap_merged_worktrees()
    first_seen = {
        (f["repo"], f["number"]): float(f["first_seen_ts"])
        for f in fresh
    }
    return first_seen, newly_detected


def ack_fresh():
    def mutate():
        state = load_state()
        state["fresh"] = []
        save_state(state)
    with_state_lock(mutate)


def open_url(url):
    if not url:
        return
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    try:
        subprocess.Popen(
            [opener, url],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        pass


def repo_cwd(repo):
    return str(CODE_DIR / repo)


def dispatch_pr_agent(repo, number, slashcmd):
    """Fire-and-forget: open a tmux window running an autonomous claude lane
    for this PR (e.g. /why-failing N, /address-feedback N). Returns a status
    string. No-op fallback (returns the manual command) when not in tmux."""
    cwd = repo_cwd(repo)
    verb = slashcmd.lstrip("/").split()[0][:10]
    if not os.environ.get("TMUX"):
        return f"not in tmux — run: claude \"{slashcmd}\" (in {repo})"
    try:
        subprocess.Popen(
            ["tmux", "new-window", "-d", "-c", cwd, "-n", f"pr{number}-{verb}",
             "claude", slashcmd],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
        )
    except OSError as e:
        return f"dispatch failed: {e}"
    return f"dispatched {slashcmd} → tmux window pr{number}-{verb}"


def trunc(s, n):
    if len(s) <= n:
        return s
    return s[:max(0, n - 1)] + "…"


def fresh_style(age_s, blink_on):
    if age_s < 0:
        age_s = 0
    if age_s < 1.0:
        if blink_on:
            return f"\033[7;32m▍{RESET}", BOLD
        return f"{GREEN}{BOLD}▍{RESET}", BOLD
    if age_s < NEW_WINDOW_S * 0.33:
        return f"{GREEN}{BOLD}▍{RESET}", BOLD
    if age_s < NEW_WINDOW_S * 0.66:
        return f"{GREEN}▍{RESET}", ""
    return f"{DIM}{GREEN}▍{RESET}", DIM


def state_badge(st):
    color = STATE_COLORS.get(st, "")
    dim = DIM if st == "CLOSED" else ""
    return f"{dim}{color}{st:>6}{RESET}"


def render(out, rows, first_seen, blink_on=True, cols=None, cursor=None):
    if not rows:
        out.write(f"{BOLD}git-watch{RESET}  {GREEN}no PRs{RESET}\n")
        return

    counts = {}
    for r in rows:
        counts[r["state"]] = counts.get(r["state"], 0) + 1

    parts = []
    for st in ("OPEN", "DRAFT", "MERGED", "CLOSED"):
        if st in counts:
            color = STATE_COLORS.get(st, "")
            parts.append(f"{color}{counts[st]} {st.lower()}{RESET}")

    out.write(f"{BOLD}git-watch{RESET}  {' · '.join(parts)}\n\n")

    shown = rows[:LIMIT]
    if cols is None:
        cols = 80
        try:
            cols = os.get_terminal_size().columns
        except OSError:
            pass

    max_repo_w = max((min(len(r["repo"]), 18) for r in shown), default=0)
    max_num_w = max((len(str(r["number"])) + 1 for r in shown), default=2)
    has_ci = any(r["state"] in ("OPEN", "DRAFT") for r in shown)
    ci_col_w = 4 if has_ci else 0
    right_len = 2 + max_repo_w + 2 + max_num_w
    # -3: leading selection caret (1) + bar (1) + space (1)
    title_w = max(20, cols - 3 - ci_col_w - right_len)

    now = time.time()
    prev_state = None
    for idx, r in enumerate(shown):
        is_selected = (cursor == idx)
        if r["state"] != prev_state:
            if prev_state is not None:
                out.write("\n")
            color = STATE_COLORS.get(r["state"], "")
            count = counts.get(r["state"], 0)
            out.write(f" {BOLD}{color}{r['state']}{RESET} {DIM}({count}){RESET}\n")
            prev_state = r["state"]

        repo_disp = trunc(r["repo"], 18).ljust(max_repo_w)
        num_disp = f"#{r['number']}".rjust(max_num_w)

        key = (r["repo"], r["number"])
        if key in first_seen:
            age = now - first_seen[key]
            bar, subj_sgr = fresh_style(age, blink_on)
        else:
            bar = " "
            subj_sgr = ""

        caret = f"{CYAN}{BOLD}▸{RESET}" if is_selected else " "
        show_ci = r["state"] in ("OPEN", "DRAFT")
        if show_ci:
            ci_badge = CI_BADGES.get(r.get("ci", "none"), CI_BADGES["none"])
            prefix = f"{caret}{bar} {ci_badge} "
            row_title_w = title_w
        else:
            prefix = f"{caret}{bar} "
            row_title_w = title_w + ci_col_w

        title_disp = trunc(r["title"], row_title_w).ljust(row_title_w)

        if is_selected:
            s_open = f"\033[7m{CYAN}"
            s_close = RESET
        else:
            s_open = subj_sgr
            s_close = RESET if subj_sgr else ""

        out.write(
            f"{prefix}"
            f"{s_open}{title_disp}{s_close}  "
            f"{MAGENTA}{repo_disp}{RESET}  "
            f"{DIM}{num_disp}{RESET}\n"
        )


def cmd_once():
    rows = collect()
    first_seen, newly = update_fresh(rows)
    if BELL and newly > 0:
        sys.stdout.write("\a")
    render(sys.stdout, rows, first_seen)


def cmd_loop():
    while True:
        rows = collect()
        first_seen, newly = update_fresh(rows)
        if BELL and newly > 0:
            sys.stdout.write("\a")
        sys.stdout.write("\033[H\033[J")
        render(sys.stdout, rows, first_seen)
        sys.stdout.write(f"\n{DIM}poll {int(POLL_S)}s · ctrl-c quits{RESET}\n")
        sys.stdout.flush()
        time.sleep(POLL_S)


def cmd_watch():
    fd = sys.stdin.fileno()
    if not sys.stdin.isatty():
        cmd_once()
        return

    old_attr = termios.tcgetattr(fd)
    frame_idx = 0
    cursor = 0
    status = ""
    status_until = 0.0

    # Polling runs on a background thread so the input loop never blocks on
    # `gh` network calls. The thread writes results into `shared` under a lock;
    # the main loop only renders + handles keys, so keypresses stay instant.
    shared = {"rows": [], "first_seen": {}, "bell": False, "loaded": False}
    shared_lock = threading.Lock()
    poll_now = threading.Event()
    stop = threading.Event()

    def leave_tui():
        sys.stdout.write("\033[?25h\033[?1049l")
        sys.stdout.flush()
        termios.tcsetattr(fd, termios.TCSADRAIN, old_attr)

    def enter_tui():
        tty.setcbreak(fd)
        sys.stdout.write("\033[?25l\033[?1049h")
        sys.stdout.flush()
        poll_now.set()  # force a fresh poll on return

    def suspend_run(shell_cmd, cwd):
        """Drop out of the alt-screen, run a shell command (e.g. gh | less)
        with the terminal restored, then re-enter the live pane."""
        leave_tui()
        try:
            subprocess.run(shell_cmd, shell=True, cwd=cwd)
        except (OSError, KeyboardInterrupt):
            pass
        enter_tui()

    def confirm_merge(pr):
        leave_tui()
        try:
            ans = input(
                f"Merge #{pr['number']} '{pr['title']}' "
                f"--squash --delete-branch? [y/N] "
            )
            if ans.strip().lower() in ("y", "yes"):
                subprocess.run(
                    ["gh", "pr", "merge", str(pr["number"]),
                     "--squash", "--delete-branch"],
                    cwd=repo_cwd(pr["repo"]),
                )
                input("— enter to return —")
        except (EOFError, KeyboardInterrupt):
            pass
        enter_tui()

    def poll_loop():
        while not stop.is_set():
            rows = collect()
            first_seen, newly = update_fresh(rows)
            with shared_lock:
                shared["rows"] = rows
                shared["first_seen"] = first_seen
                shared["loaded"] = True
                if BELL and newly > 0:
                    shared["bell"] = True
            poll_now.wait(POLL_S)
            poll_now.clear()

    poller = threading.Thread(target=poll_loop, daemon=True)

    try:
        tty.setcbreak(fd)
        sys.stdout.write("\033[?25l\033[?1049h")
        sys.stdout.flush()
        poller.start()

        while True:
            now = time.time()
            with shared_lock:
                rows = shared["rows"]
                first_seen = shared["first_seen"]
                loaded = shared["loaded"]
                ring_bell = shared["bell"]
                shared["bell"] = False
            if ring_bell:
                sys.stdout.write("\a")

            n_shown = len(rows[:LIMIT])
            cursor = max(0, min(cursor, n_shown - 1)) if n_shown else 0
            blink_on = (frame_idx % 2 == 0)

            try:
                term_cols, _ = os.get_terminal_size()
            except OSError:
                term_cols = 80

            buf = []
            class _Buf:
                def write(self, s): buf.append(s)
            render(_Buf(), rows, first_seen, blink_on=blink_on,
                   cols=term_cols, cursor=cursor)
            sys.stdout.write("\033[H\033[J")
            sys.stdout.write("".join(buf))
            sys.stdout.write(
                f"\n{DIM}↑/↓ move · ⏎ browser · c checks · v comments · "
                f"w why-fail · f feedback · m merge · a ack · q quit{RESET}\n"
            )
            if not loaded:
                sys.stdout.write(f"{DIM}polling…{RESET}\n")
            if status and now < status_until:
                sys.stdout.write(f"{CYAN}{status}{RESET}\n")
            sys.stdout.flush()

            r, _, _ = select.select([sys.stdin], [], [], FRAME_S)
            if r:
                # Read raw bytes off the fd — sys.stdin's buffering would hide
                # the [A/[B tail of an arrow sequence from the next select().
                data = os.read(fd, 8)
                shown = rows[:LIMIT]
                sel = shown[cursor] if 0 <= cursor < len(shown) else None

                if data in (b"q", b"\x03", b"\x04"):
                    break
                elif data == b"a":
                    ack_fresh()
                    with shared_lock:
                        shared["first_seen"] = {}
                    first_seen = {}
                elif data in (b"\r", b"\n") and sel:
                    open_url(sel["url"])
                elif data in (b"k", b"\x1b[A"):
                    cursor -= 1
                elif data in (b"j", b"\x1b[B"):
                    cursor += 1
                elif data == b"c" and sel:
                    suspend_run(
                        f"gh pr checks {sel['number']} | less -R",
                        repo_cwd(sel["repo"]),
                    )
                elif data == b"v" and sel:
                    suspend_run(
                        f"gh pr view {sel['number']} --comments | less -R",
                        repo_cwd(sel["repo"]),
                    )
                elif data == b"m" and sel:
                    confirm_merge(sel)
                elif data == b"w" and sel:
                    status = dispatch_pr_agent(
                        sel["repo"], sel["number"], f"/why-failing {sel['number']}")
                    status_until = time.time() + 6
                elif data == b"f" and sel:
                    status = dispatch_pr_agent(
                        sel["repo"], sel["number"], f"/address-feedback {sel['number']}")
                    status_until = time.time() + 6
                n_shown = len(rows[:LIMIT])
                cursor = max(0, min(cursor, n_shown - 1)) if n_shown else 0
            frame_idx += 1
    finally:
        stop.set()
        poll_now.set()
        sys.stdout.write("\033[?25h\033[?1049l")
        sys.stdout.flush()
        termios.tcsetattr(fd, termios.TCSADRAIN, old_attr)


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "once":
        cmd_once()
    elif cmd == "ack":
        ack_fresh()
    elif cmd == "loop":
        cmd_loop()
    elif cmd in ("", "watch", "live"):
        cmd_watch()
    else:
        sys.stderr.write(f"git-watch: unknown command {cmd!r}\n")
        sys.stderr.write("usage: git-watch [watch | once | loop | ack]\n")
        sys.exit(2)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
