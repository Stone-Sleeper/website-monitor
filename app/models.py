from pydantic import BaseModel, HttpUrl


class SiteCreate(BaseModel):
    url: HttpUrl
    name: str
    check_interval: int = 300


class SiteUpdate(BaseModel):
    name: str | None = None
    check_interval: int | None = None
    status: str | None = None


class SiteResponse(BaseModel):
    id: int
    url: str
    name: str
    check_interval: int
    last_hash: str | None
    last_checked: str | None
    last_changed: str | None
    status: str
    created_at: str


class SnapshotResponse(BaseModel):
    id: int
    site_id: int
    content_hash: str
    checked_at: str
    changed: bool
    diff_html: str | None


class NotificationResponse(BaseModel):
    id: int
    site_id: int
    snapshot_id: int | None
    message: str
    notification_type: str
    read: bool
    created_at: str


class SmtpSettings(BaseModel):
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    notify_email: str = ""
    email_enabled: bool = False
