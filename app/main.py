import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.database import get_db, init_db
from app.models import (
    NotificationResponse,
    SiteCreate,
    SiteResponse,
    SiteUpdate,
    SmtpSettings,
    SnapshotResponse,
)
from app.monitor import check_site
from app.notifier import get_smtp_settings, save_smtp_settings
from app.scheduler import (
    load_all_sites,
    schedule_site,
    start_scheduler,
    stop_scheduler,
    unschedule_site,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    start_scheduler()
    await load_all_sites()
    yield
    stop_scheduler()


app = FastAPI(title="Website Monitor", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
async def index():
    return FileResponse("static/index.html")


# ── Sites ──


@app.get("/api/sites", response_model=list[SiteResponse])
async def list_sites():
    async with get_db() as db:
        cursor = await db.execute("SELECT * FROM sites ORDER BY created_at DESC")
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


@app.post("/api/sites", response_model=SiteResponse, status_code=201)
async def create_site(site: SiteCreate):
    async with get_db() as db:
        try:
            cursor = await db.execute(
                "INSERT INTO sites (url, name, check_interval) VALUES (?, ?, ?)",
                (str(site.url), site.name, site.check_interval),
            )
            await db.commit()
            site_id = cursor.lastrowid
        except Exception:
            raise HTTPException(status_code=400, detail="URL already being monitored")

        cursor = await db.execute("SELECT * FROM sites WHERE id = ?", (site_id,))
        row = await cursor.fetchone()

    schedule_site(site_id, site.name, str(site.url), site.check_interval)

    # Do an initial check immediately
    await check_site(site_id)

    # Re-fetch after the initial check
    async with get_db() as db:
        cursor = await db.execute("SELECT * FROM sites WHERE id = ?", (site_id,))
        row = await cursor.fetchone()

    return dict(row)


@app.get("/api/sites/{site_id}", response_model=SiteResponse)
async def get_site(site_id: int):
    async with get_db() as db:
        cursor = await db.execute("SELECT * FROM sites WHERE id = ?", (site_id,))
        row = await cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Site not found")
        return dict(row)


@app.put("/api/sites/{site_id}", response_model=SiteResponse)
async def update_site(site_id: int, update: SiteUpdate):
    async with get_db() as db:
        cursor = await db.execute("SELECT * FROM sites WHERE id = ?", (site_id,))
        row = await cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Site not found")

        fields = []
        values = []
        if update.name is not None:
            fields.append("name = ?")
            values.append(update.name)
        if update.check_interval is not None:
            fields.append("check_interval = ?")
            values.append(update.check_interval)
        if update.status is not None:
            fields.append("status = ?")
            values.append(update.status)

        if fields:
            values.append(site_id)
            await db.execute(
                f"UPDATE sites SET {', '.join(fields)} WHERE id = ?",
                values,
            )
            await db.commit()

        cursor = await db.execute("SELECT * FROM sites WHERE id = ?", (site_id,))
        updated = await cursor.fetchone()

        if updated["status"] == "active":
            schedule_site(
                site_id,
                updated["name"],
                updated["url"],
                updated["check_interval"],
            )
        else:
            unschedule_site(site_id)

        return dict(updated)


@app.delete("/api/sites/{site_id}", status_code=204)
async def delete_site(site_id: int):
    async with get_db() as db:
        cursor = await db.execute("SELECT * FROM sites WHERE id = ?", (site_id,))
        if not await cursor.fetchone():
            raise HTTPException(status_code=404, detail="Site not found")
        await db.execute("DELETE FROM sites WHERE id = ?", (site_id,))
        await db.commit()
    unschedule_site(site_id)


@app.post("/api/sites/{site_id}/check")
async def trigger_check(site_id: int):
    async with get_db() as db:
        cursor = await db.execute("SELECT * FROM sites WHERE id = ?", (site_id,))
        if not await cursor.fetchone():
            raise HTTPException(status_code=404, detail="Site not found")
    result = await check_site(site_id)
    return result or {"changed": False}


# ── Snapshots ──


@app.get("/api/sites/{site_id}/snapshots", response_model=list[SnapshotResponse])
async def list_snapshots(site_id: int, limit: int = Query(default=20, le=100)):
    async with get_db() as db:
        cursor = await db.execute(
            "SELECT id, site_id, content_hash, checked_at, changed, diff_html "
            "FROM snapshots WHERE site_id = ? ORDER BY id DESC LIMIT ?",
            (site_id, limit),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


# ── Notifications ──


@app.get("/api/notifications", response_model=list[NotificationResponse])
async def list_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, le=200),
):
    async with get_db() as db:
        query = "SELECT * FROM notifications"
        params: list = []
        if unread_only:
            query += " WHERE read = 0"
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        cursor = await db.execute(query, params)
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


@app.get("/api/notifications/unread-count")
async def unread_count():
    async with get_db() as db:
        cursor = await db.execute("SELECT COUNT(*) as count FROM notifications WHERE read = 0")
        row = await cursor.fetchone()
        return {"count": row["count"]}


@app.put("/api/notifications/{notification_id}/read")
async def mark_read(notification_id: int):
    async with get_db() as db:
        await db.execute("UPDATE notifications SET read = 1 WHERE id = ?", (notification_id,))
        await db.commit()
    return {"ok": True}


@app.put("/api/notifications/read-all")
async def mark_all_read():
    async with get_db() as db:
        await db.execute("UPDATE notifications SET read = 1")
        await db.commit()
    return {"ok": True}


# ── Settings ──


@app.get("/api/settings/smtp")
async def get_settings():
    return await get_smtp_settings()


@app.put("/api/settings/smtp")
async def update_settings(settings: SmtpSettings):
    await save_smtp_settings(settings.model_dump())
    return {"ok": True}
