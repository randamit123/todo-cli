# todo

A clean CLI task manager written in Python, with optional Notion sync.

Tasks are stored locally in `~/.todo/tasks.json`.

## Requirements

- Python 3.10 or later
- pip

## Installation

```bash
cd todo-cli
pip install -e .
```

This installs the `todo` command globally into your Python environment's bin
directory. If that directory is already on your PATH (it is for most virtual
environments and Homebrew Python setups), you can run `todo` from any directory.

### Without installing

If you prefer not to install, run the script directly:

```bash
cd todo-cli
python todo.py [subcommand]
```

You can also create a shell alias in your `~/.zshrc` or `~/.bashrc`:

```bash
alias todo="python /path/to/todo-cli/todo.py"
```

## Usage

```
todo                                    show all tasks
todo list                               show all tasks
todo list --tag CVPR                    filter by tag
todo list --status "not started"        filter by status
todo add "Task name"                    add a task (medium priority, no due date)
todo add "Task name" --tag CS181 --priority high --due 2026-03-09 --notes "..."
todo done <id>                          mark a task complete
todo undone <id>                        mark a task not started
todo remove <id>                        permanently remove a task
todo sync                               pull tasks from Notion
todo setup                              configure Notion credentials
```

### Priority colors

Output uses ANSI color codes. High priority tasks appear in red, medium in
yellow, and low in green. Completed tasks are rendered dim with strikethrough.

## Notion integration

### One-time setup

Run the interactive setup wizard:

```bash
todo setup
```

This stores your Notion token and database ID in `~/.todo/config.json`.

Alternatively, set environment variables (these take precedence over the
config file):

```bash
export NOTION_TOKEN="secret_..."
export NOTION_DATABASE_ID="your-database-id"
```

### Notion database schema

Your Notion database must have the following properties:

| Property  | Type      | Maps to       |
|-----------|-----------|---------------|
| Task      | Title     | name          |
| Class     | Select    | tag           |
| Due Date  | Date      | due_date      |
| Status    | Select    | status        |
| Notes     | Rich text | notes         |

Status select options should include: `Not started`, `In progress`, `Complete`.

### Sync commands

Pull all Notion tasks into your local store (merge, no duplicates):

```bash
todo sync
```

Add a task locally and create it in Notion at the same time:

```bash
todo add "Submit paper" --tag CVPR --priority high --due 2026-04-01 --sync
```

## Data files

| File                   | Purpose                          |
|------------------------|----------------------------------|
| `~/.todo/tasks.json`   | All local tasks                  |
| `~/.todo/config.json`  | Notion token and database ID     |
