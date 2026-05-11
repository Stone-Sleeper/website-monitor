import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.database import get_db
from app.monitor import check_site
from app.notifier import send_email_notification

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()


async def _run_check(site_id: int, site_name: str, url: str):
    logger.info("Checking site: %s (%s)", site_name, url)
    try:
        result = await check_site(site_id)
        if result and result.get("changed"):
            logger.info("Change detected on %s", site_name)
            async with get_db() as db:
                cursor = await db.execute(
                    "SELECT diff_html FROM snapshots WHERE site_id = ? ORDER BY id DESC LIMIT 1",
                    (site_id,),
                )
                row = await cursor.fetchone()
                diff_html = row["diff_html"] if row else None

            await send_email_notification(
                site_name,
                url,
                f"Change detected on {site_name}",
                diff_html,
            )
    except Exception as e:
        logger.error("Error checking site %s: %s", site_name, e)


def schedule_site(site_id: int, site_name: str, url: str, interval_seconds: int):
    job_id = f"site_{site_id}"
    if scheduler.get_job(job_id):
        scheduler.remove_job(job_id)

    scheduler.add_job(
        _run_check,
        trigger=IntervalTrigger(seconds=interval_seconds),
        id=job_id,
        args=[site_id, site_name, url],
        replace_existing=True,
        max_instances=1,
    )
    logger.info("Scheduled site %s every %d seconds", site_name, interval_seconds)


def unschedule_site(site_id: int):
    job_id = f"site_{site_id}"
    if scheduler.get_job(job_id):
        scheduler.remove_job(job_id)
        logger.info("Unscheduled site %d", site_id)


async def load_all_sites():
    async with get_db() as db:
        cursor = await db.execute("SELECT * FROM sites WHERE status = 'active'")
        sites = await cursor.fetchall()
        for site in sites:
            schedule_site(site["id"], site["name"], site["url"], site["check_interval"])
        logger.info("Loaded %d active sites", len(sites))


def start_scheduler():
    if not scheduler.running:
        scheduler.start()
        logger.info("Scheduler started")


def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")
