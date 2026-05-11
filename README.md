# Website Monitor

A self-hosted web application that monitors websites for changes and sends notifications when content updates are detected.

## Features

- **Add any URL** — monitor any public website for content changes
- **Configurable intervals** — check every minute, 5 minutes, hourly, or daily
- **Visual diffs** — see exactly what changed with highlighted additions/deletions
- **Email notifications** — get notified via email when a monitored site changes
- **In-app notifications** — notification center with unread badges
- **Check history** — browse past snapshots and diffs for each site
- **Pause/resume** — temporarily stop monitoring without removing the site
- **Manual checks** — trigger an immediate check with one click

## Tech Stack

- **Backend:** Python, FastAPI, SQLite, APScheduler
- **Frontend:** Vanilla HTML/CSS/JavaScript
- **Change Detection:** Content hashing (SHA-256) + text diff

## Quick Start

### Prerequisites

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) (recommended) or pip

### Install & Run

```bash
# Clone the repo
git clone https://github.com/Stone-Sleeper/website-monitor.git
cd website-monitor

# Install dependencies
uv sync

# Run the app
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open [http://localhost:8000](http://localhost:8000) in your browser.

### Using pip

```bash
pip install -e .
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Configuration

### Email Notifications

Configure SMTP settings in the Settings page of the dashboard:

1. Navigate to **Settings**
2. Enable email notifications
3. Fill in your SMTP credentials (Gmail, SendGrid, etc.)
4. Set the notification recipient email

For Gmail, use an [App Password](https://support.google.com/accounts/answer/185833).

### Environment Variables

| Variable | Default | Description |
|---|---|---|
| `MONITOR_DB_PATH` | `monitor.db` | SQLite database file path |

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/sites` | List all monitored sites |
| `POST` | `/api/sites` | Add a new site |
| `GET` | `/api/sites/:id` | Get site details |
| `PUT` | `/api/sites/:id` | Update site settings |
| `DELETE` | `/api/sites/:id` | Remove a site |
| `POST` | `/api/sites/:id/check` | Trigger immediate check |
| `GET` | `/api/sites/:id/snapshots` | Get check history |
| `GET` | `/api/notifications` | List notifications |
| `PUT` | `/api/notifications/:id/read` | Mark notification read |
| `PUT` | `/api/notifications/read-all` | Mark all read |
| `GET` | `/api/settings/smtp` | Get SMTP settings |
| `PUT` | `/api/settings/smtp` | Update SMTP settings |

## License

MIT
