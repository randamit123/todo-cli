"""
notion_sync.py - Notion REST API integration.

Reads NOTION_TOKEN and NOTION_DATABASE_ID from environment variables,
falling back to ~/.todo/config.json if the env vars are not set.

Notion property mapping:
  "Task"     (title)      -> task name
  "Class"    (select)     -> tag
  "Due Date" (date)       -> due_date
  "Status"   (select)     -> status
  "Notes"    (rich_text)  -> notes

"""

import os
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from dotenv import load_dotenv

# Load .env from the project directory (same folder as this file)
load_dotenv(Path(__file__).parent / ".env")

NOTION_API_BASE = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"

# Canonical status values — match Notion select option names exactly
STATUS_NOT_STARTED = "Not Started"
STATUS_IN_PROGRESS = "In Progress"
STATUS_DONE = "Done"


def _headers(token: str) -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Notion-Version": NOTION_VERSION,
    }


def get_credentials(config: Optional[Dict[str, Any]] = None) -> Tuple[str, str]:
    """
    Return (notion_token, database_id).
    Environment variables take precedence over config file values.
    """
    token = os.environ.get("NOTION_TOKEN", "")
    db_id = os.environ.get("NOTION_DATABASE_ID", "")

    if config and not token:
        token = config.get("notion_token", "")
    if config and not db_id:
        db_id = config.get("notion_database_id", "")

    return token, db_id


def fetch_all_pages(token: str, database_id: str) -> List[Dict[str, Any]]:
    """Query the Notion database and return all page objects (handles pagination)."""
    url = f"{NOTION_API_BASE}/databases/{database_id}/query"
    headers = _headers(token)
    pages: List[Dict[str, Any]] = []
    cursor: Optional[str] = None

    while True:
        body: Dict[str, Any] = {}
        if cursor:
            body["start_cursor"] = cursor

        resp = requests.post(url, headers=headers, json=body, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        pages.extend(data.get("results", []))

        if not data.get("has_more"):
            break
        cursor = data.get("next_cursor")

    return pages


def _get_title(prop: Dict[str, Any]) -> str:
    return "".join(item.get("plain_text", "") for item in prop.get("title", []))


def _get_select(prop: Dict[str, Any]) -> str:
    # Notion has two property types that work like selects:
    # "select" (standard) and the native "status" type — handle both.
    val = prop.get("select") or prop.get("status")
    return val.get("name", "") if val else ""


def _get_date(prop: Dict[str, Any]) -> str:
    d = prop.get("date")
    return d.get("start", "") if d else ""


def _get_rich_text(prop: Dict[str, Any]) -> str:
    return "".join(item.get("plain_text", "") for item in prop.get("rich_text", []))


def page_to_task(page: Dict[str, Any]) -> Dict[str, Any]:
    """Convert a Notion page object to a local task dict (without a local id)."""
    props = page.get("properties", {})

    name = _get_title(props.get("Task", {}))
    tag = _get_select(props.get("Class", {}))
    due_date = _get_date(props.get("Due Date", {}))
    status = _get_select(props.get("Status", {})) or STATUS_NOT_STARTED
    notes = _get_rich_text(props.get("Notes", {}))

    return {
        "notion_page_id": page["id"],
        "name": name,
        "tag": tag or "MISC",
        "due_date": due_date,
        "status": status,
        "notes": notes,
    }


def create_page(token: str, database_id: str, task: Dict[str, Any]) -> str:
    """Create a new Notion page from a local task dict. Returns the new page ID."""
    url = f"{NOTION_API_BASE}/pages"
    headers = _headers(token)

    props: Dict[str, Any] = {
        "Task": {
            "title": [{"text": {"content": task.get("name", "")}}]
        },
        "Class": {
            "select": {"name": task.get("tag", "MISC")}
        },
        "Status": {
            "status": {"name": task.get("status", STATUS_NOT_STARTED)}
        },
    }

    due = task.get("due_date", "")
    if due:
        props["Due Date"] = {"date": {"start": due}}

    notes = task.get("notes", "")
    if notes:
        props["Notes"] = {"rich_text": [{"text": {"content": notes}}]}

    body = {
        "parent": {"database_id": database_id},
        "properties": props,
    }

    resp = requests.post(url, headers=headers, json=body, timeout=15)
    if not resp.ok:
        raise Exception(f"{resp.status_code}: {resp.text}")
    return resp.json()["id"]


def update_page(token: str, page_id: str, task: Dict[str, Any]) -> None:
    """Push local task fields to an existing Notion page."""
    url = f"{NOTION_API_BASE}/pages/{page_id}"
    headers = _headers(token)

    props: Dict[str, Any] = {
        "Task": {
            "title": [{"text": {"content": task.get("name", "")}}]
        },
        "Class": {
            "select": {"name": task.get("tag", "MISC")}
        },
        # Use the native "status" key, not "select", for Notion Status properties
        "Status": {
            "status": {"name": task.get("status", STATUS_NOT_STARTED)}
        },
    }

    due = task.get("due_date", "")
    props["Due Date"] = {"date": {"start": due}} if due else {"date": None}

    notes = task.get("notes", "")
    props["Notes"] = {
        "rich_text": [{"text": {"content": notes}}] if notes else []
    }

    resp = requests.patch(url, headers=headers, json={"properties": props}, timeout=15)
    if not resp.ok:
        raise Exception(f"{resp.status_code}: {resp.text}")


def push_all(
    token: str,
    database_id: str,
    local_tasks: List[Dict[str, Any]],
) -> Tuple[int, int]:
    """
    Push all local tasks to Notion.
    Tasks with a notion_page_id are updated; tasks without one are created.
    Returns (updated_count, created_count).
    """
    updated = 0
    created = 0
    for task in local_tasks:
        page_id = task.get("notion_page_id")
        if page_id:
            update_page(token, page_id, task)
            updated += 1
        else:
            new_id = create_page(token, database_id, task)
            task["notion_page_id"] = new_id
            created += 1
    return updated, created


def _stamp_completed_date(task: Dict[str, Any]) -> None:
    """Set completed_date to today if the task is Done and has no date yet."""
    if task.get("status") == STATUS_DONE and not task.get("completed_date"):
        task["completed_date"] = date.today().isoformat()


def merge_notion_tasks(
    local_tasks: List[Dict[str, Any]],
    notion_pages: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], int, int]:
    """
    Merge Notion pages into the local task list.

    Tasks that already exist (matched by notion_page_id) are updated in place.
    New Notion tasks are appended with a fresh local ID.
    Locally modified tasks are never overwritten — local changes take priority.

    Returns (merged_tasks, updated_count, added_count).
    """
    # Index local tasks by their Notion page ID for fast lookup
    local_by_notion_id: Dict[str, Dict[str, Any]] = {
        t["notion_page_id"]: t
        for t in local_tasks
        if t.get("notion_page_id")
    }

    max_id = max((t.get("id", 0) for t in local_tasks), default=0)
    updated = 0
    added = 0

    for page in notion_pages:
        notion_task = page_to_task(page)
        page_id = page["id"]

        if page_id in local_by_notion_id:
            existing = local_by_notion_id[page_id]
            if existing.get("locally_modified"):
                continue  # local edits take priority; skip Notion's version
            existing["name"] = notion_task["name"]
            existing["tag"] = notion_task["tag"]
            existing["due_date"] = notion_task["due_date"]
            existing["status"] = notion_task["status"]
            existing["notes"] = notion_task["notes"]
            _stamp_completed_date(existing)
            updated += 1
        else:
            _stamp_completed_date(notion_task)
            max_id += 1
            notion_task["id"] = max_id
            local_tasks.append(notion_task)
            added += 1

    return local_tasks, updated, added
