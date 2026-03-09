#!/usr/bin/env python3
"""
todo.py - CLI entry point for the todo task manager.

Usage:
  todo                          show all tasks
  todo add "name" [options]     add a task
  todo done <id>                mark complete
  todo undone <id>              mark not started
  todo remove <id>              delete a task
  todo list [--tag X] [--status X]
  todo sync                     pull tasks from Notion
  todo setup                    configure Notion credentials
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import date, datetime, timedelta
from typing import List, Optional

import display
import notion_sync
import storage


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _require_task(tasks: List[dict], task_id: int) -> dict:
    """Look up a task by ID, exit with an error message if not found."""
    task = storage.find_task(tasks, task_id)
    if not task:
        print(f"No task with ID {task_id}.")
        sys.exit(1)
    return task


def _notion_credentials(require: bool = True):
    """Load Notion credentials from config/env. Exits if missing and require=True."""
    config = storage.load_config()
    token, db_id = notion_sync.get_credentials(config)
    if require and (not token or not db_id):
        print("Notion credentials are not configured.")
        print("Run 'todo setup' or set NOTION_TOKEN and NOTION_DATABASE_ID.")
        sys.exit(1)
    return token, db_id


# ---------------------------------------------------------------------------
# Command handlers
# ---------------------------------------------------------------------------


def cmd_add(args: argparse.Namespace) -> None:
    tasks = storage.load_tasks()

    task: dict = {
        "id": storage.next_id(tasks),
        "name": args.name,
        "tag": args.tag or "MISC",
        "due_date": args.due or "",
        "status": "Not Started",
        "notes": args.notes or "",
        "notion_page_id": None,
    }

    if args.sync:
        token, db_id = _notion_credentials(require=True)
        try:
            page_id = notion_sync.create_page(token, db_id, task)
            task["notion_page_id"] = page_id
            print(f"Created Notion page {page_id}.")
        except Exception as exc:
            print(f"Notion sync failed: {exc}")
            print("Task saved locally only.")

    tasks.append(task)
    storage.save_tasks(tasks)
    print(f"Added task {task['id']}: {task['name']}")


AUTO_SYNC_COOLDOWN_MINUTES = 60


def _auto_sync_if_stale() -> None:
    """Silently sync from Notion if credentials exist and last sync was over an hour ago."""
    config = storage.load_config()
    token, db_id = notion_sync.get_credentials(config)
    if not token or not db_id:
        return

    last_sync = config.get("last_sync")
    if last_sync:
        try:
            elapsed = datetime.now() - datetime.fromisoformat(last_sync)
            if elapsed.total_seconds() < AUTO_SYNC_COOLDOWN_MINUTES * 60:
                return
        except ValueError:
            pass

    try:
        pages = notion_sync.fetch_all_pages(token, db_id)
        tasks = storage.load_tasks()
        tasks, _, _ = notion_sync.merge_notion_tasks(tasks, pages)
        storage.save_tasks(tasks)
        config["last_sync"] = datetime.now().isoformat()
        storage.save_config(config)
    except Exception:
        pass  # Never block the list view due to a sync failure


def _push_task_to_notion(task: dict) -> None:
    """Push a single locally-modified task to Notion and clear the dirty flag."""
    page_id = task.get("notion_page_id")
    if not page_id:
        return
    config = storage.load_config()
    token, _ = notion_sync.get_credentials(config)
    if not token:
        return
    try:
        notion_sync.update_page(token, page_id, task)
        task["locally_modified"] = False
    except Exception as exc:
        print(f"  Notion push failed: {exc}")


def cmd_done(args: argparse.Namespace) -> None:
    tasks = storage.load_tasks()
    task = _require_task(tasks, args.id)
    task["status"] = "Done"
    task["completed_date"] = datetime.now().isoformat()
    task["locally_modified"] = True
    _push_task_to_notion(task)  # clears locally_modified on success
    storage.save_tasks(tasks)
    cmd_list(args)


def cmd_undone(args: argparse.Namespace) -> None:
    tasks = storage.load_tasks()
    task = _require_task(tasks, args.id)
    task["status"] = "Not Started"
    task.pop("completed_date", None)
    task["locally_modified"] = True
    _push_task_to_notion(task)  # clears locally_modified on success
    storage.save_tasks(tasks)
    cmd_list(args)


def cmd_remove(args: argparse.Namespace) -> None:
    tasks = storage.load_tasks()
    task = _require_task(tasks, args.id)
    tasks = [t for t in tasks if t.get("id") != args.id]
    storage.save_tasks(tasks)
    print(f"Removed {args.id}: {task.get('name', '')}")
    cmd_list(args)


STATUS_SORT_KEY = {"Not Started": 0, "In Progress": 1, "Done": 2}


def _is_stale(task: dict, cutoff: date) -> bool:
    """Return True if the task has a due date older than cutoff."""
    due = task.get("due_date", "")
    if not due:
        return False
    try:
        return date.fromisoformat(due) < cutoff
    except ValueError:
        return False


def _sort_key(sort_by: str):
    def key(task: dict):
        if sort_by == "date":
            return task.get("due_date", "") or "9999-99-99"
        if sort_by == "status":
            return STATUS_SORT_KEY.get(task.get("status", "not started"), 0)
        if sort_by == "name":
            return task.get("name", "").lower()
        if sort_by == "tag":
            return task.get("tag", "").lower()
        return task.get("id", 0)
    return key


def cmd_list(args: argparse.Namespace) -> None:
    tasks = storage.load_tasks()

    tag_filter: Optional[str] = getattr(args, "tag", None)
    status_filter: Optional[str] = getattr(args, "status", None)
    show_all: bool = getattr(args, "all", False)
    sort_by: str = getattr(args, "sort", None) or "date"

    if tag_filter:
        tasks = [t for t in tasks if t.get("tag", "").lower() == tag_filter.lower()]
    if status_filter:
        tasks = [t for t in tasks if t.get("status", "").lower() == status_filter.lower()]

    if not show_all:
        # Hide tasks due more than 7 days ago and any completed tasks
        cutoff = date.today() - timedelta(days=7)
        done = [t for t in tasks if t.get("status") == "Done"]
        tasks = [t for t in tasks if not _is_stale(t, cutoff)]
        tasks = [t for t in tasks if t.get("status") != "Done"]

        # Include the 3 most recently completed tasks, sorted in with the rest
        done_sorted = sorted(done, key=lambda t: t.get("completed_date", ""), reverse=True)
        tasks = sorted(tasks + done_sorted[:3], key=_sort_key(sort_by))
        display.display_tasks(tasks)
        return

    tasks = sorted(tasks, key=_sort_key(sort_by))
    display.display_tasks(tasks)


def cmd_sync(args: argparse.Namespace) -> None:
    token, db_id = _notion_credentials(require=True)

    print("Connecting to Notion...")
    try:
        pages = notion_sync.fetch_all_pages(token, db_id)
    except Exception as exc:
        print(f"Failed to fetch from Notion: {exc}")
        sys.exit(1)

    if getattr(args, "debug", False):
        print(f"\n  Fetched {len(pages)} page(s) from Notion. Showing first 10 status values:\n")
        for page in pages[:10]:
            props = page.get("properties", {})
            name_prop = props.get("Task", {})
            name = "".join(i.get("plain_text", "") for i in name_prop.get("title", []))
            status_prop = props.get("Status", {})
            raw = status_prop.get("select") or status_prop.get("status")
            status_raw = raw.get("name", "(empty)") if raw else "(no Status property)"
            print(f"  {name[:40]:<40}  raw status: {status_raw!r}")
        print()

    tasks = storage.load_tasks()
    tasks, updated, added = notion_sync.merge_notion_tasks(tasks, pages)
    storage.save_tasks(tasks)

    config = storage.load_config()
    config["last_sync"] = datetime.now().isoformat()
    storage.save_config(config)
    print(f"Sync complete. {updated} task(s) updated, {added} task(s) added.")

    # Show the same filtered view as a normal todo list
    cutoff = date.today() - timedelta(days=7)
    visible = [t for t in tasks if not _is_stale(t, cutoff) and t.get("status") != "Done"]
    visible = sorted(visible, key=_sort_key("date"))
    display.display_tasks(visible)


def cmd_push(args: argparse.Namespace) -> None:
    token, db_id = _notion_credentials(require=True)
    tasks = storage.load_tasks()

    dirty = [t for t in tasks if t.get("locally_modified")]
    if not dirty:
        print("Nothing to push — no local changes since last sync.")
        return

    print(f"Pushing {len(dirty)} changed task(s) to Notion...")
    failed = 0
    for task in dirty:
        try:
            notion_sync.update_page(token, task["notion_page_id"], task)
            task["locally_modified"] = False
        except Exception as exc:
            print(f"  Failed task {task.get('id')} ({task.get('name', '')}): {exc}")
            failed += 1

    storage.save_tasks(tasks)
    succeeded = len(dirty) - failed
    print(f"Push complete. {succeeded} task(s) updated in Notion.")


def cmd_notify(args: argparse.Namespace) -> None:
    """Send an iMessage with today's urgent tasks."""

    tasks = storage.load_tasks()

    # Filter to active tasks only, sorted by date
    cutoff = date.today() - timedelta(days=7)
    active = [t for t in tasks if not _is_stale(t, cutoff) and t.get("status") != "Done"]
    active = sorted(active, key=_sort_key("date"))

    if not active:
        message = "✅ Todo: nothing urgent today!"
    else:
        lines = ["📋 Todo for today:"]
        for t in active[:8]:  # cap at 8 so the message isn't overwhelming
            due = t.get("due_date", "")
            due_str = f" (due {due})" if due else ""
            status = t.get("status", "")
            tag = t.get("tag", "")
            lines.append(f"• [{tag}] {t.get('name', '')}{due_str} — {status}")
        if len(active) > 8:
            lines.append(f"  ...and {len(active) - 8} more")
        message = "\n".join(lines)

    phone = os.environ.get("NOTIFY_PHONE", "")
    if not phone:
        print("NOTIFY_PHONE not set in .env — cannot send notification.")
        return

    # AppleScript can't embed newlines in string literals — join with `return` keyword
    as_message = '" & return & "'.join(message.replace('"', "'").split("\n"))
    script = f"""
tell application "Messages"
    set targetService to 1st service whose service type = iMessage
    set targetBuddy to buddy "{phone}" of targetService
    send "{as_message}" to targetBuddy
end tell
"""
    result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if result.returncode == 0:
        print("Notification sent.")
    else:
        print(f"Failed to send: {result.stderr.strip()}")


def cmd_session(args: argparse.Namespace) -> None:
    """Open a small todo list window pinned to the top of the screen."""

    todo_cmd = "/opt/anaconda3/envs/todo-cli/bin/todo"
    interval = args.interval
    # Approximate pixel height from line count (11px per line + 25px top offset)
    win_bottom = 25 + args.lines * 11
    refresh_cmd = f"while true; do clear; {todo_cmd} list; sleep {interval}; done"

    # Don't open a second window if one is already running
    check = subprocess.run(
        ["osascript", "-e",
         'tell application "Terminal" to return count of windows whose name contains "todo-session"'],
        capture_output=True, text=True,
    )
    if check.returncode == 0 and check.stdout.strip() not in ("0", ""):
        return

    # Open a small Terminal window at the top of the screen for the todo list
    script = f"""
tell application "Terminal"
    set todoWin to do script "{refresh_cmd}"
    set custom title of todoWin to "todo-session"
    set bounds of window 1 to {{0, 25, 840, {win_bottom}}}
end tell
"""
    subprocess.run(["osascript", "-e", script], check=True)

    # Resize the current terminal to sit just below the todo window
    sys.stdout.write("\033[8;40;105t")
    sys.stdout.flush()


def cmd_close(args: argparse.Namespace) -> None:
    """Close the todo list window and write the sentinel to disable auto-start."""

    flag = os.path.join(storage.TODO_DIR, ".no-session")
    storage.ensure_dir()
    open(flag, "w").close()

    script = """
tell application "Terminal"
    close (every window whose name contains "todo-session")
end tell
"""
    subprocess.run(["osascript", "-e", script], capture_output=True)
    print("Todo window closed. Run 'todo session' to start it again.")


def cmd_setup(args: argparse.Namespace) -> None:
    config = storage.load_config()

    print()
    print("Notion integration setup")
    print()
    print("You will need a Notion integration token and the ID of your tasks database.")
    print("Leave a field blank to keep the current value.")
    print()

    current_token = config.get("notion_token", "")
    current_db = config.get("notion_database_id", "")

    token_prompt = (
        f"Notion API token [{current_token[:8] + '...' if current_token else 'not set'}]: "
    )
    db_prompt = (
        f"Notion database ID [{current_db if current_db else 'not set'}]: "
    )

    token_input = input(token_prompt).strip()
    db_input = input(db_prompt).strip()

    if token_input:
        config["notion_token"] = token_input
    if db_input:
        config["notion_database_id"] = db_input

    storage.save_config(config)

    print()
    print(f"Config saved to {storage.CONFIG_FILE}")
    print()
    print("You can also override these at any time with environment variables:")
    print("  NOTION_TOKEN=<token>")
    print("  NOTION_DATABASE_ID=<database_id>")
    print()


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="todo",
        description="A clean CLI task manager with optional Notion sync.",
    )
    sub = parser.add_subparsers(dest="command")

    # add
    p_add = sub.add_parser("add", help="Add a new task.")
    p_add.add_argument("name", help="Task name.")
    p_add.add_argument("--tag", help="Tag label (e.g. CS181, CVPR).", default=None)
    p_add.add_argument("--due", help="Due date in YYYY-MM-DD format.", default=None)
    p_add.add_argument("--notes", help="Optional notes.", default=None)
    p_add.add_argument("--sync", action="store_true", help="Also create the task in Notion.")

    # done
    p_done = sub.add_parser("done", help="Mark a task complete.")
    p_done.add_argument("id", type=int, help="Task ID.")

    # undone
    p_undone = sub.add_parser("undone", help="Mark a task not started.")
    p_undone.add_argument("id", type=int, help="Task ID.")

    # remove
    p_remove = sub.add_parser("remove", help="Remove a task permanently.")
    p_remove.add_argument("id", type=int, help="Task ID.")

    # list
    p_list = sub.add_parser("list", help="List tasks, with optional filters.")
    p_list.add_argument("--tag", help="Filter by tag.", default=None)
    p_list.add_argument("--status", help='Filter by status (e.g. "not started").', default=None)
    p_list.add_argument("--all", action="store_true", help="Include tasks due more than 7 days ago.")
    p_list.add_argument(
        "--sort",
        choices=["date", "status", "name", "tag"],
        default="date",
        help="Sort tasks by a field (default: date).",
    )

    # sync
    p_sync = sub.add_parser("sync", help="Pull all tasks from Notion and merge locally.")
    p_sync.add_argument("--debug", action="store_true", help="Print raw Notion status values to diagnose sync issues.")

    # push / setup / close / notify
    sub.add_parser("push", help="Push all local tasks to Notion.")
    sub.add_parser("setup", help="Configure Notion token and database ID.")
    sub.add_parser("close", help="Kill the todo session and disable auto-start.")
    sub.add_parser("notify", help="Send an iMessage with today's urgent tasks.")

    # session
    p_session = sub.add_parser("session", help="Open a todo list window pinned to the top of the screen.")
    p_session.add_argument("--lines", type=int, default=27, help="Height of the shell pane in lines (default: 27).")
    p_session.add_argument("--interval", type=int, default=60, help="Refresh interval in seconds (default: 60).")

    return parser


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


# Custom help text — argparse suppresses epilogs when subparsers are present,
# so we intercept -h before parse_args() and print this manually.
HELP_TEXT = """\
usage: todo [-h] {add,done,undone,remove,list,sync,push,setup,close,notify,session} ...

A clean CLI task manager with optional Notion sync.

commands:
  add <name> [--tag TAG] [--due YYYY-MM-DD] [--notes TEXT] [--sync]
  done <id>
  undone <id>
  remove <id>
  list [--tag TAG] [--status STATUS] [--sort date|status|name|tag] [--all]
  sync [--debug]
  push
  setup
  close
  notify
  session [--interval SECS] [--lines N]

options:
  -h, --help  show this help message and exit
"""


def main() -> None:
    if len(sys.argv) == 2 and sys.argv[1] in ("-h", "--help"):
        print(HELP_TEXT, end="")
        return

    parser = build_parser()
    args = parser.parse_args()

    dispatch = {
        "add": cmd_add,
        "done": cmd_done,
        "undone": cmd_undone,
        "remove": cmd_remove,
        "list": cmd_list,
        "sync": cmd_sync,
        "push": cmd_push,
        "setup": cmd_setup,
        "session": cmd_session,
        "close": cmd_close,
        "notify": cmd_notify,
    }

    handler = dispatch.get(args.command)
    if handler is None:
        # No subcommand given — run auto-sync then show the list
        _auto_sync_if_stale()
        cmd_list(args)
    else:
        handler(args)


if __name__ == "__main__":
    main()
