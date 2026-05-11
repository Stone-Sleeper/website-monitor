import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.database import get_db

logger = logging.getLogger(__name__)


async def get_smtp_settings() -> dict:
    defaults = {
        "smtp_host": "",
        "smtp_port": "587",
        "smtp_user": "",
        "smtp_password": "",
        "smtp_from": "",
        "notify_email": "",
        "email_enabled": "false",
    }
    async with get_db() as db:
        cursor = await db.execute(
            "SELECT key, value FROM settings "
            "WHERE key LIKE 'smtp_%' OR key IN ('notify_email', 'email_enabled')"
        )
        rows = await cursor.fetchall()
        for row in rows:
            defaults[row["key"]] = row["value"]
    return defaults


async def save_smtp_settings(settings: dict):
    async with get_db() as db:
        for key, value in settings.items():
            await db.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )
        await db.commit()


async def send_email_notification(site_name: str, url: str, message: str, diff_html: str | None):
    settings = await get_smtp_settings()
    if settings.get("email_enabled", "false").lower() != "true":
        logger.info("Email notifications disabled, skipping")
        return

    smtp_host = settings.get("smtp_host", "")
    smtp_port = int(settings.get("smtp_port", "587"))
    smtp_user = settings.get("smtp_user", "")
    smtp_password = settings.get("smtp_password", "")
    smtp_from = settings.get("smtp_from", "")
    notify_email = settings.get("notify_email", "")

    if not all([smtp_host, smtp_user, smtp_password, smtp_from, notify_email]):
        logger.warning("SMTP settings incomplete, skipping email")
        return

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"Website Change Detected: {site_name}"
    msg["From"] = smtp_from
    msg["To"] = notify_email

    text_body = f"{message}\n\nURL: {url}"
    diff_section = ""
    if diff_html:
        diff_section = (
            "<h3>Changes:</h3>"
            "<div style='background: #0f3460; padding: 15px; "
            "border-radius: 4px; overflow-x: auto;'>"
            + diff_html
            + "</div>"
        )
    html_body = (
        "<html><body style='font-family: Arial, sans-serif; "
        "max-width: 600px; margin: 0 auto;'>"
        "<div style='background: #1a1a2e; color: #e0e0e0; "
        "padding: 20px; border-radius: 8px 8px 0 0;'>"
        "<h2 style='margin: 0; color: #00d4ff;'>"
        "Website Change Detected</h2></div>"
        "<div style='padding: 20px; background: #16213e; "
        "color: #e0e0e0; border-radius: 0 0 8px 8px;'>"
        f"<p><strong>Site:</strong> {site_name}</p>"
        f"<p><strong>URL:</strong> <a href='{url}' "
        f"style='color: #00d4ff;'>{url}</a></p>"
        f"<p>{message}</p>"
        f"{diff_section}"
        "</div></body></html>"
    )

    msg.attach(MIMEText(text_body, "plain"))
    msg.attach(MIMEText(html_body, "html"))

    try:
        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.sendmail(smtp_from, [notify_email], msg.as_string())
        logger.info("Email notification sent to %s", notify_email)
    except Exception as e:
        logger.error("Failed to send email: %s", e)
