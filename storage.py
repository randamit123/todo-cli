"""
storage.py - Persistent task and config storage using JSON files.
"""

import json
import os
from typing import Any, Dict, List, Optional

TODO_DIR = os.path.expanduser("~/.todo")
TASKS_FILE = os.path.join(TODO_DIR, "tasks.json")
CONFIG_FILE = os.path.join(TODO_DIR, "config.json")

VALID_STATUSES = ["Not Started", "In Progress", "Done"]

# Maps legacy lowercase status strings to canonical values
_STATUS_MIGRATION: Dict[str, str] = {
    "complete": "Done",
    "done": "Done",
    "not started": "Not Started",
    "in progress": "In Progress",
}


def _migrate_task(task: Dict[str, Any]) -> bool:
    """Normalize legacy status values to canonical form. Returns True if changed."""
    raw = task.get("status", "")
    canonical = _STATUS_MIGRATION.get(raw.lower())
    if canonical:
        task["status"] = canonical
        return True
    return False


def ensure_dir() -> None:
    os.makedirs(TODO_DIR, exist_ok=True)


def load_tasks() -> List[Dict[str, Any]]:
    ensure_dir()
    if not os.path.exists(TASKS_FILE):
        return []
    with open(TASKS_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    tasks = data if isinstance(data, list) else []
    # Migrate any old status values and persist if anything changed
    migrated = any(_migrate_task(task) for task in tasks)
    if migrated:
        save_tasks(tasks)
    return tasks


def save_tasks(tasks: List[Dict[str, Any]]) -> None:
    ensure_dir()
    with open(TASKS_FILE, "w", encoding="utf-8") as f:
        json.dump(tasks, f, indent=2, ensure_ascii=True)


def load_config() -> Dict[str, Any]:
    ensure_dir()
    if not os.path.exists(CONFIG_FILE):
        return {}
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_config(config: Dict[str, Any]) -> None:
    ensure_dir()
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=True)


def next_id(tasks: List[Dict[str, Any]]) -> int:
    """Return the next available task ID (max existing + 1)."""
    if not tasks:
        return 1
    return max(t.get("id", 0) for t in tasks) + 1


def find_task(tasks: List[Dict[str, Any]], task_id: int) -> Optional[Dict[str, Any]]:
    """Return the task with the given ID, or None if not found."""
    for task in tasks:
        if task.get("id") == task_id:
            return task
    return None
