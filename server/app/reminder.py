"""ntfy reminder when nothing has been written for tomorrow yet."""
import json
import os
from datetime import timedelta

from .store import _atomic_write
from .tasks import tasks_on
from .util import http_get, log

TITLE = "Ferraz Times"
MESSAGE = "O que tens para amanhã? Ainda não escreveste nada na agenda."


def check(cfg, now, fetch=http_get):
    """Sends one reminder for each REMIND_AT time that passes with no tasks for tomorrow."""
    if not cfg.ntfy_url:
        return False
    today = now.strftime("%Y-%m-%d")
    passed = [t for t in cfg.remind_at if t <= now.strftime("%H:%M")]
    state = os.path.join(cfg.data_dir, "reminders.json")
    try:
        with open(state, encoding="utf-8") as f:
            sent = json.load(f)
    except (OSError, ValueError):
        sent = {}
    done = sent.get("times", []) if sent.get("date") == today else []
    if not [t for t in passed if t not in done]:
        return False
    if tasks_on(cfg.data_dir, (now + timedelta(days=1)).strftime("%Y-%m-%d")):
        return False
    headers = {"Title": TITLE, "Tags": "memo"}
    if cfg.ntfy_token:
        headers["Authorization"] = "Bearer " + cfg.ntfy_token
    try:
        fetch(cfg.ntfy_url, headers=headers, data=MESSAGE.encode("utf-8"), method="POST")
    except Exception as e:
        log(f"ntfy failed: {type(e).__name__}: {e}")  # retries on the next loop
        return False
    # if the server was off, all the times already passed count as a single reminder
    _atomic_write(state, {"date": today, "times": passed})
    log("agenda reminder sent")
    return True
