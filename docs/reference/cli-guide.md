# CLI Commands Reference

Complete reference for all Taskdog CLI commands.

## Task Creation & Updates

### add - Create a new task

```bash
taskdog add "Task name" [-p PRIORITY] [--fixed] [-d DEP_ID] [-t TAG] [-D DEADLINE] [-e HOURS] [-s START] [-E END]
```

Create a new task with optional priority, dependencies, tags, deadline, estimate (hours) and planned schedule. Multiple `-d` and `-t` flags are allowed. Dates must be given as `"YYYY-MM-DD HH:MM:SS"`.

**Examples:**

```bash
taskdog add "Design phase" -p 150
taskdog add "Implementation" -p 100 -d 1 -t backend -t api
taskdog add "Team meeting" --fixed  # Won't be rescheduled
taskdog add "Write report" -D "2027-10-25 18:00:00" -e 4
```

### update - Multi-field update

```bash
taskdog update ID [--expected-version N] [--name NAME] [--priority N] [--status STATUS] [--planned-start DATE] [--planned-end DATE] [--deadline DATE] [--estimated-duration HOURS]
```

Update multiple task fields at once. Dates must be given as `"YYYY-MM-DD HH:MM:SS"`.

To protect an edit based on an earlier read, pass the version from `taskdog show ID`
with `--expected-version`. Without this option, `update` fetches the current version
just before saving. If the task has changed since the specified or fetched version,
the update fails. Run `taskdog show ID` again to review the changes before retrying.

**Examples:**

```bash
taskdog update 1 --priority 200 --deadline "2027-10-25 18:00:00"
taskdog update 2 --name "New task name" --expected-version 3
```

## Task Management

### start - Start tasks

```bash
taskdog start ID...
```

Start one or more tasks. Records actual start time and changes status to IN_PROGRESS.

**Examples:**

```bash
taskdog start 1
taskdog start 2 3 4  # Batch operation
```

### done - Complete tasks

```bash
taskdog done ID...
```

Mark tasks as completed. Records actual end time.

**Examples:**

```bash
taskdog done 1
taskdog done 2 3 4  # Batch operation
```

### pause - Pause tasks

```bash
taskdog pause ID...
```

Pause tasks and reset to PENDING status. Clears timestamps.

**Examples:**

```bash
taskdog pause 1
taskdog pause 2 3  # Batch operation
```

### cancel - Cancel tasks

```bash
taskdog cancel ID...
```

Mark tasks as CANCELED.

**Examples:**

```bash
taskdog cancel 1
taskdog cancel 2 3  # Batch operation
```

### reopen - Reopen tasks

```bash
taskdog reopen ID...
```

Reopen completed or canceled tasks. Resets to PENDING status.

**Examples:**

```bash
taskdog reopen 1
taskdog reopen 2 3  # Batch operation
```

### rm - Remove tasks

```bash
taskdog rm ID... [--hard]
```

Remove tasks. Default is soft delete (sets is_archived=true). Use `--hard` for permanent deletion.

**Examples:**

```bash
taskdog rm 1        # Soft delete (can be restored)
taskdog rm 2 --hard # Permanent deletion
```

### restore - Restore soft-deleted tasks

```bash
taskdog restore ID...
```

Restore previously archived (soft-deleted) tasks.

**Examples:**

```bash
taskdog restore 1
taskdog restore 2 3  # Batch operation
```

## Dependencies

### dep add - Add task dependency

```bash
taskdog dep add TASK_ID DEPENDS_ON_ID
```

Add a dependency relationship. Includes circular dependency detection.

**Examples:**

```bash
taskdog dep add 2 1  # Task 2 depends on task 1
```

### dep rm - Remove task dependency

```bash
taskdog dep rm TASK_ID DEP_ID
```

Remove a dependency relationship.

**Examples:**

```bash
taskdog dep rm 2 1
```

## Tags Management

### tag - Manage tags

```bash
taskdog tag list            # List all tags with counts
taskdog tag list ID         # Show tags for a task
taskdog tag set ID TAG1...  # Set tags for a task (replaces existing)
taskdog tag rm TAG_NAME     # Delete a tag from all tasks
```

**Examples:**

```bash
taskdog tag list                    # List all tags
taskdog tag list 1                  # Show task 1's tags
taskdog tag set 1 urgent backend    # Set tags for task 1
taskdog tag rm urgent               # Delete the "urgent" tag everywhere
```

## Optimization

### optimize - Auto-schedule tasks

```bash
taskdog optimize [TASK_IDS]... -a ALGORITHM -m HOURS [--start-date DATE] [-f] [--include-all-days]
```

Auto-generate optimal task schedules based on priorities, deadlines, and dependencies. `-a/--algorithm` and `-m/--max-hours-per-day` are required; there is no default algorithm. Pass task IDs to optimize only those tasks.

**Available Algorithms:**

- `greedy` - Schedule highest priority tasks first
- `balanced` - Distribute workload evenly across days
- `backward` - Schedule from deadline backwards
- `priority_first` - Strict priority ordering
- `earliest_deadline` - Schedule tasks with earliest deadlines first
- `round_robin` - Rotate through tasks to minimize context switching
- `dependency_aware` - Prioritize tasks that unblock others
- `genetic` - Use genetic algorithm for optimization
- `monte_carlo` - Use Monte Carlo simulation

**Features:**

- Respects fixed tasks and dependencies
- Distributes workload across weekdays
- Avoids weekends and holidays unless `--include-all-days` is given
- Honors max_hours_per_day constraint

**Examples:**

```bash
taskdog optimize -a greedy -m 8
taskdog optimize -a balanced -m 6 --start-date 2027-10-22
taskdog optimize 1 2 3 -a greedy -m 8   # Only tasks 1, 2 and 3
taskdog optimize -a greedy -m 8 -f      # Force re-optimization
```

## Visualization

### list - Table view

```bash
taskdog list [OPTIONS]
```

Display tasks in table format with filtering and sorting.

**Options:**

- `--sort FIELD` - Sort by: id, priority, deadline, name, status, planned_start, created_at, updated_at
- `-r/--reverse` - Reverse sort order
- `-a/--all` - Include archived tasks (default: non-archived only)
- `-f/--fields LIST` - Custom field selection
- `--status STATUS` - Filter by status: pending, in_progress, completed, canceled
- `-t/--tag TAG` - Filter by tags (multiple tags use OR logic)
- `-s/--start-date DATE` - Show tasks with any date field on or after DATE
- `-e/--end-date DATE` - Show tasks with any date field on or before DATE

**Examples:**

```bash
taskdog list
taskdog list --sort priority -r
taskdog list --status pending --tag backend
taskdog list -a  # Show archived tasks too
```

### gantt - Gantt chart

```bash
taskdog gantt [OPTIONS]
```

Display visual timeline with workload analysis. Supports same filter/sort options as list.

**Features:**

- Visual timeline with daily hours
- Status symbols (◆)
- Weekend coloring
- Workload summary
- Strikethrough for finished tasks

**Examples:**

```bash
taskdog gantt
taskdog gantt --sort priority
taskdog gantt --start-date 2025-10-20 --end-date 2025-10-30
```

### show - Task details

```bash
taskdog show ID [--raw]
```

Show detailed information for a task, including notes. Notes are rendered as markdown by default.

**Examples:**

```bash
taskdog show 1
taskdog show 1 --raw  # Show raw markdown
```

### export - Export tasks

```bash
taskdog export [OPTIONS]
```

Export tasks to JSON or CSV format. Exports non-archived tasks by default.

**Options:**

- `--format FORMAT` - json (default), csv, or markdown
- `-o/--output FILE` - Output file path
- `-f/--fields LIST` - Custom field selection
- `-a/--all` - Include archived tasks
- `--status STATUS` - Filter by status
- `-t/--tag TAG` - Filter by tags
- `--start-date DATE` - Filter by date range
- `--end-date DATE` - Filter by date range

**Examples:**

```bash
taskdog export
taskdog export --format csv -o tasks.csv
taskdog export --format markdown -o tasks.md
taskdog export --status pending -t backend
```

### timeline - Daily work timeline

```bash
taskdog timeline [-d DATE]
```

Show when tasks were actually worked on during one day, based on their actual start and end times. Defaults to today.

**Examples:**

```bash
taskdog timeline
taskdog timeline -d 2026-01-29
```

## Analytics

### stats - Task statistics

```bash
taskdog stats [--period PERIOD] [--focus FOCUS]
```

Display task statistics and analytics.

**Options:**

- `-p/--period` - all (default), 7d, 30d
- `-f/--focus` - all (default), basic, time, estimation, deadline, priority, trends

**Examples:**

```bash
taskdog stats
taskdog stats -p 7d -f time
taskdog stats --period 30d --focus trends
```

### audit list - Operation history

```bash
taskdog audit list [-c CLIENT] [-o OPERATION] [-t TASK_ID] [--since DATE] [--until DATE] [-n LIMIT] [--failed]
```

Display the history of operations performed via the API (audit logs). Shows the latest 100 by default (max 1000 with `-n`).

**Examples:**

```bash
taskdog audit list
taskdog audit list --task 123
taskdog audit list --operation complete_task --since 2025-12-01
taskdog audit list --failed
```

## Maintenance

### fix-times - Correct actual times

```bash
taskdog fix-times ID [-s DATETIME] [-e DATETIME] [-d HOURS]
```

Correct a task's actual start/end timestamps and actual duration. Pass an empty string (`""`) to clear a value.

**Examples:**

```bash
taskdog fix-times 1 -s "2025-10-20 09:00:00" -e "2025-10-20 12:00:00"
taskdog fix-times 1 -d 2.5
taskdog fix-times 1 -e ""   # Clear actual end
```

### db - Back up and restore the database

```bash
taskdog db backup [-o FILE]
taskdog db restore FILE [-y]
```

`backup` writes a physical `.db` snapshot (default: `./taskdog-backup-YYYYMMDD-HHMMSS.db`). `restore` restores the database from such a snapshot; it is applied when the server restarts. `-y` skips the confirmation prompt.

**Examples:**

```bash
taskdog db backup -o taskdog.db.bak
taskdog db restore taskdog.db.bak
```

## Notes & TUI

### note - Edit task notes

```bash
taskdog note ID
```

Edit markdown notes for a task using `$EDITOR`.

**Examples:**

```bash
taskdog note 1
```

### tui - Interactive TUI

```bash
taskdog tui
```

Launch full-screen interactive terminal user interface.

**Key features:**

- Real-time task search and filtering
- Keyboard shortcuts for quick operations
- Sort by deadline, priority, planned start, or ID
- Visual status indicators with colors
- Task details panel with dependencies

See [Interactive TUI](../index.md) section in README for full keyboard shortcuts.

## Task States

Tasks can be in one of four states:

- **PENDING**: Not started (yellow)
- **IN_PROGRESS**: Being worked on (blue)
- **COMPLETED**: Finished (green)
- **CANCELED**: Won't be done (red)

**Note**: Archived tasks (soft-deleted) retain their original status and can be restored with `taskdog restore`.

## Tags

Tasks can be organized with tags for better categorization and filtering.

**Examples:**

```bash
# Add task with tags
taskdog add "Backend API" --tag backend --tag api

# Manage tags
taskdog tag list                # List all tags with counts
taskdog tag list 1              # Show tags for task 1
taskdog tag set 1 urgent backend  # Set tags (replaces existing)

# Filter by tags
taskdog list --tag backend     # Show tasks with 'backend' tag
taskdog list --tag api --tag db  # OR logic: tasks with 'api' OR 'db'
```

**Tag behavior:**

- Tags are case-sensitive
- Multiple tags can be assigned to a task
- Tags are automatically created when first used
- Filtering with multiple tags uses OR logic
- Empty or whitespace-only tags are not allowed
