import hashlib
import logging
from datetime import datetime, timezone

import httpx
from bs4 import BeautifulSoup
from diff_match_patch import diff_match_patch

from app.database import get_db

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def extract_text(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript", "meta", "link", "head"]):
        tag.decompose()
    return soup.get_text(separator="\n", strip=True)


def compute_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_diff_html(old_text: str, new_text: str) -> str:
    dmp = diff_match_patch()
    diffs = dmp.diff_main(old_text, new_text)
    dmp.diff_cleanupSemantic(diffs)
    return dmp.diff_prettyHtml(diffs)


async def fetch_page(url: str) -> str:
    async with httpx.AsyncClient(
        timeout=30.0,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return resp.text


async def check_site(site_id: int) -> dict | None:
    async with get_db() as db:
        cursor = await db.execute("SELECT * FROM sites WHERE id = ?", (site_id,))
        site = await cursor.fetchone()
        if not site or site["status"] != "active":
            return None

        url = site["url"]
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

        try:
            html = await fetch_page(url)
        except Exception as e:
            logger.error("Failed to fetch %s: %s", url, e)
            await db.execute(
                "UPDATE sites SET last_checked = ? WHERE id = ?",
                (now, site_id),
            )
            await db.commit()

            await db.execute(
                "INSERT INTO notifications (site_id, message, notification_type) VALUES (?, ?, ?)",
                (site_id, f"Failed to fetch {url}: {e}", "error"),
            )
            await db.commit()
            return {"changed": False, "error": str(e)}

        text = extract_text(html)
        content_hash = compute_hash(text)
        changed = site["last_hash"] is not None and content_hash != site["last_hash"]

        diff_html = None
        if changed:
            prev_cursor = await db.execute(
                "SELECT content_text FROM snapshots WHERE site_id = ? ORDER BY id DESC LIMIT 1",
                (site_id,),
            )
            prev = await prev_cursor.fetchone()
            if prev and prev["content_text"]:
                diff_html = make_diff_html(prev["content_text"], text)

        await db.execute(
            "INSERT INTO snapshots "
            "(site_id, content_hash, content_text, checked_at, changed, diff_html) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (site_id, content_hash, text, now, changed, diff_html),
        )

        update_fields = "last_hash = ?, last_checked = ?"
        update_params: list = [content_hash, now]
        if changed:
            update_fields += ", last_changed = ?"
            update_params.append(now)
        update_params.append(site_id)

        await db.execute(
            f"UPDATE sites SET {update_fields} WHERE id = ?",
            update_params,
        )
        await db.commit()

        if changed:
            snapshot_cursor = await db.execute("SELECT last_insert_rowid()")
            snapshot_row = await snapshot_cursor.fetchone()
            snapshot_id = snapshot_row[0] if snapshot_row else None

            await db.execute(
                "INSERT INTO notifications (site_id, snapshot_id, message, notification_type) "
                "VALUES (?, ?, ?, ?)",
                (
                    site_id,
                    snapshot_id,
                    f"Change detected on {site['name']} ({url})",
                    "change",
                ),
            )
            await db.commit()

        return {"changed": changed, "hash": content_hash}
