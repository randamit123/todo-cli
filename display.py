"""
display.py - Terminal output formatting with ANSI color support.

Row coloring is based on due-date urgency:
  overdue           -> red
  due within 2 days -> amber
  due within a week -> bright white
  further out       -> muted gray
  Done              -> dim + strikethrough

The Tag cell always shows the tag's own unique color, independent of
the row urgency color. Every tag has a stable color across all runs.
"""

from datetime import date
from typing import Any, Dict, List

# Core ANSI escape codes
RESET = "\033[0m"
BOLD = "\033[1m"
UNDERLINE = "\033[4m"
DIM = "\033[2m"

# Row colors by urgency
OVERDUE = "\033[91m"       # bright red
AMBER = "\033[38;5;214m"   # orange-amber
SOON = "\033[97m"          # bright white
NORMAL = "\033[37m"        # soft gray

# Stable 12-color palette for tags — each tag gets a consistent color via hash
TAG_PALETTE = [
    "\033[38;5;141m",  # soft purple
    "\033[38;5;74m",   # sky blue
    "\033[38;5;150m",  # sage green
    "\033[38;5;215m",  # peach
    "\033[38;5;110m",  # slate blue
    "\033[38;5;179m",  # warm gold
    "\033[38;5;116m",  # teal
    "\033[38;5;210m",  # soft coral
    "\033[38;5;183m",  # lavender
    "\033[38;5;157m",  # mint
    "\033[38;5;222m",  # light yellow
    "\033[38;5;109m",  # muted cyan-blue
]

_tag_color_cache: Dict[str, str] = {}


def tag_color(tag: str) -> str:
    """Return a stable ANSI color for a tag, consistent across runs."""
    if not tag:
        return NORMAL
    if tag not in _tag_color_cache:
        _tag_color_cache[tag] = TAG_PALETTE[hash(tag.lower()) % len(TAG_PALETTE)]
    return _tag_color_cache[tag]


def _urgency_color(due_date_str: str) -> str:
    """Return an ANSI color based on how close the due date is."""
    if not due_date_str:
        return NORMAL
    try:
        due = date.fromisoformat(due_date_str)
    except ValueError:
        return NORMAL
    delta = (due - date.today()).days
    if delta < 0:
        return OVERDUE
    if delta <= 2:
        return AMBER
    if delta <= 7:
        return SOON
    return NORMAL


# Unicode combining strikethrough — applied character-by-character for Done tasks
COMBINING_STRIKETHROUGH = "\u0336"


def _truncate(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    return text[: max_len - 3] + "..."


def _strike(text: str, width: int) -> str:
    """Apply unicode combining strikethrough to each character, then pad with plain spaces."""
    struck = "".join(c + COMBINING_STRIKETHROUGH for c in text)
    return struck + " " * (width - len(text))


def _col_widths(tasks: List[Dict[str, Any]]) -> Dict[str, int]:
    """Calculate column widths dynamically based on task content."""
    widths: Dict[str, int] = {
        "id": len("ID"),
        "name": len("Name"),
        "tag": len("Tag"),
        "due": len("Due"),
        "status": len("Status"),
        "notes": len("Notes"),
    }
    for t in tasks:
        widths["id"] = max(widths["id"], len(str(t.get("id", ""))))
        widths["tag"] = max(widths["tag"], len(t.get("tag", "")))
        widths["due"] = max(widths["due"], len(t.get("due_date", "")))
        widths["status"] = max(widths["status"], len(t.get("status", "")))
        notes = t.get("notes", "")
        widths["notes"] = max(widths["notes"], min(len(notes), 30))

    max_name = max((len(t.get("name", "")) for t in tasks), default=len("Name"))
    widths["name"] = max(min(max_name, 40), len("Name"))

    return widths


def display_tasks(tasks: List[Dict[str, Any]]) -> None:
    if not tasks:
        print(f"\n  {DIM}No tasks found.{RESET}\n")
        return

    w = _col_widths(tasks)

    header = (
        "  "
        + "ID".ljust(w["id"])
        + "   "
        + "Name".ljust(w["name"])
        + "   "
        + "Tag".ljust(w["tag"])
        + "   "
        + "Due".ljust(w["due"])
        + "   "
        + "Status".ljust(w["status"])
    )
    if w["notes"] > len("Notes"):
        header += "   " + "Notes".ljust(w["notes"])

    print()
    print(f"{BOLD}{UNDERLINE}{header}{RESET}")
    print()

    for task in tasks:
        _print_task_row(task, w)

    print()


def _print_task_row(task: Dict[str, Any], w: Dict[str, int]) -> None:
    is_done = task.get("status") == "Done"
    tag = task.get("tag", "")
    due = task.get("due_date", "")
    notes = task.get("notes", "")

    id_str = str(task.get("id", "")).ljust(w["id"])
    name_str = _truncate(task.get("name", ""), w["name"]).ljust(w["name"])
    tag_str = tag.ljust(w["tag"])
    due_str = due.ljust(w["due"])
    sta_str = task.get("status", "").ljust(w["status"])

    notes_str = ""
    if notes and w["notes"] > len("Notes"):
        notes_str = "   " + _truncate(notes, w["notes"]).ljust(w["notes"])

    if is_done:
        # Strikethrough is applied per-character; padding must be plain spaces after
        id_raw = str(task.get("id", ""))
        name_raw = _truncate(task.get("name", ""), w["name"])
        tag_raw = tag
        due_raw = due
        sta_raw = task.get("status", "")

        row = (
            "  "
            + _strike(id_raw, w["id"])
            + "   "
            + _strike(name_raw, w["name"])
            + "   "
            + _strike(tag_raw, w["tag"])
            + "   "
            + _strike(due_raw, w["due"])
            + "   "
            + _strike(sta_raw, w["status"])
        )
        if notes and w["notes"] > len("Notes"):
            notes_raw = _truncate(notes, w["notes"])
            row += "   " + _strike(notes_raw, w["notes"])
        print(f"{DIM}{row}{RESET}")
    else:
        rc = _urgency_color(due)
        tc = tag_color(tag)
        # Tag cell gets its own color inline; the rest of the row uses urgency color
        print(
            f"{rc}  {id_str}   {name_str}   {RESET}"
            f"{tc}{tag_str}{RESET}"
            f"{rc}   {due_str}   {sta_str}{notes_str}{RESET}"
        )


