"""Running the instance: maintenance mode, the webhooks and their history.

Administrators only, like diagnostics next to it (auth_guard.py names the
prefixes)."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.services import admin_log, maintenance, webhooks
from app.settings import settings

router = APIRouter(prefix="/api/admin", tags=["admin"])


class MaintenanceIn(BaseModel):
    on: bool
    note: str = Field(default="", max_length=maintenance.NOTE_MAX)


@router.put(
    "/maintenance",
    summary="Switch maintenance mode on or off",
    description="While it is on, everything can be read and nothing can be changed, by nobody and by no token "
    "(services/maintenance.py). This is the one change that stays possible.",
)
def set_maintenance(body: MaintenanceIn, request: Request):
    user = getattr(request.state, "user", None) or {}
    state = maintenance.switch(body.on, body.note, user.get("username", ""))
    admin_log.record(request, "maintenance.on" if state["on"] else "maintenance.off", "", state["note"])
    return state


@router.get(
    "/webhooks",
    summary="Where changes are announced, and what arrived",
    description="The addresses from WEBHOOK_URLS by host (the path is the secret), what each one gets, and the "
    "latest deliveries with their state: ok, waiting for another attempt, or failed (services/webhooks.py).",
)
def list_webhooks():
    return {"targets": webhooks.targets(), "deliveries": webhooks.deliveries()}


@router.post("/webhooks/{index}/test", summary="Send one test message now")
def test_webhook(index: int, request: Request):
    if not 0 <= index < len(settings.webhook_urls):
        raise HTTPException(status_code=404, detail="There is no such webhook.")
    result = webhooks.test(index)
    admin_log.record(request, "webhook.test", webhooks.targets()[index]["host"], result["answer"])
    return result
