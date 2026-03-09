# todo

A clean CLI task manager written in Python, with optional Notion sync and daily iMessage notifications.

Tasks are stored locally in `~/.todo/tasks.json`.

## Requirements

- Python 3.10 or later
- pip

## Installation

```bash
cd todo-cli
pip install -e .
```

This installs the `todo` command globally into your Python environment's bin directory.

### Without installing

```bash
alias todo="python /path/to/todo-cli/todo.py"
```

## Configuration

Copy `.env.example` to `.env` and fill in your values — the tool will not work without this:

```bash
cp .env.example .env
```

Then edit `.env`:

```
NOTION_TOKEN=your_notion_integration_token
NOTION_DATABASE_ID=your_notion_database_id
NOTIFY_PHONE=your_10_digit_phone_number
```

- **NOTION_TOKEN** — your Notion integration secret (from [notion.so/my-integrations](https://www.notion.so/my-integrations))
- **NOTION_DATABASE_ID** — the ID of your Notion tasks database (found in the database URL)
- **NOTIFY_PHONE** — your phone number for daily iMessage notifications (macOS only)

> `.env` is listed in `.gitignore` and will never be committed.

## Usage

```
todo                                    show all active tasks
todo add "Task name"                    add a task
todo add "Task name" --tag CS181 --due 2026-03-09 --notes "..." --sync
todo done <id>                          mark a task complete
todo undone <id>                        mark a task not started
todo remove <id>                        permanently remove a task
todo list                               list tasks
todo list --tag CVPR                    filter by tag
todo list --status "not started"        filter by status
todo list --all                         include old and completed tasks
todo sync                               pull tasks from Notion
todo push                               push local changes to Notion
todo setup                              configure Notion credentials interactively
todo notify                             send an iMessage with today's urgent tasks
todo session [--interval SECS]          open a floating todo window (macOS)
todo close                              close the floating window
```

## Display

- **Red** — overdue
- **Amber** — due within 2 days
- **White** — due within a week
- **Gray** — due further out
- **Strikethrough** — completed (last 3 shown)

## Notion integration

### Database schema

Your Notion database must have the following properties:

| Property  | Type      | Maps to  |
|-----------|-----------|----------|
| Task      | Title     | name     |
| Class     | Select    | tag      |
| Due Date  | Date      | due_date |
| Status    | Select    | status   |
| Notes     | Rich text | notes    |

Status select options must include: `Not Started`, `In Progress`, `Done`.

### Sync behavior

- `todo sync` — pulls all Notion tasks and merges locally (locally modified tasks are never overwritten)
- `todo push` — pushes local changes back to Notion
- Auto-sync runs silently in the background if credentials exist and last sync was over an hour ago

## Daily iMessage notifications

`todo notify` sends an iMessage to `NOTIFY_PHONE` with your most urgent active tasks, sorted by due date.

A macOS launchd agent runs this automatically at **8:00 AM** each day. If your Mac is asleep at 8am, it fires on next wake.

Agent plist: `~/Library/LaunchAgents/com.todo.notify.plist`

## Data files

| File                  | Purpose                      |
|-----------------------|------------------------------|
| `~/.todo/tasks.json`  | All local tasks              |
| `~/.todo/config.json` | Notion token and database ID (legacy — use .env instead) |
| `.env`                | Credentials and phone number |
