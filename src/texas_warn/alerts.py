"""Tell a person when a run fails. Apprise sends to email, Slack, Teams, Discord and others.

The address often contains a password or token, so it comes from the environment and is never logged.
"""
import os

import apprise
from prefect.logging.loggers import flow_run_logger
from prefect.utilities.urls import url_for

SETTING = "TEXAS_WARN_ALERT_URL"
HELP = "Address formats: https://github.com/caronc/apprise/wiki"


def channel() -> apprise.Apprise | None:
    """Where alerts go, or None if nobody has set it. A wrong address is an error, not a silent gap."""
    address = os.environ.get(SETTING, "").strip()
    if not address:
        return None
    out = apprise.Apprise()
    if not out.add(address) or not len(out):
        raise ValueError(f"{SETTING} is not an address that Apprise understands. {HELP}")
    return out


def send(title: str, body: str, kind=apprise.NotifyType.FAILURE) -> None:
    to = channel()
    if to is None:
        raise ValueError(f"{SETTING} is not set, so nobody would be told about a failed run. {HELP}")
    if not to.notify(title=title, body=body, notify_type=kind):
        raise OSError(f"the alert was not delivered. Check {SETTING} and the network")


def run_failed(flow, flow_run, state) -> None:
    """Prefect calls this when a run fails or crashes. A problem here must not hide the real error."""
    log = flow_run_logger(flow_run, flow)
    link = url_for(flow_run)
    body = "\n".join(filter(None, [
        f"Run: {flow_run.name}", f"Reason: {(state.message or 'not given')[:1000]}", link and f"Logs: {link}",
        "What to do: docs/operations.md"]))
    try:
        send(f"Texas WARN pipeline: run {state.name.lower()}", body)
        log.info("Alert sent")
    except Exception as e:
        log.error("No alert was sent: %s", e)
