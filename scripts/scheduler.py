#!/usr/bin/env python3
"""Chained, deterministic scheduler. Only dispatches the existing publisher."""
from __future__ import annotations

import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from due_post import LATE_LIMIT, TZ, already_logged, queue, scheduled_at

WAITS = [2, 4, 6, 8, 10, 15, 20, 30, 45, 60, 90, 120, 150, 180, 240, 300, 360, 420, 480, 540]
FINAL_WINDOW = 12 * 60
GROUP_WINDOW = 6 * 60
MARGIN = 3 * 60
ACTIVE = ("queued", "in_progress", "waiting", "pending", "requested")


def now_utc():
    return datetime.now(timezone.utc)


def output(**values):
    for key, value in values.items():
        print(f"{key}={value}", flush=True)
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            for key, value in values.items():
                f.write(f"{key}={value}\n")


class APIError(RuntimeError):
    def __init__(self, status, message):
        super().__init__(f"GitHub API {status}: {message}")
        self.status = status


def api(method, path, body=None):
    repo = os.environ.get("GITHUB_REPOSITORY", "Riicksouzaa/casa-pratica-conteudo")
    url = f"https://api.github.com/repos/{repo}/{path}"
    data = json.dumps(body).encode() if body is not None else None
    attempts = 4 if method == "GET" else 3
    for attempt in range(attempts):
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": "Bearer " + os.environ["GH_TOKEN"],
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "casa-pratica-scheduler",
            "Content-Type": "application/json",
        })
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                raw = response.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            message = e.read().decode("utf-8", "replace")[:500]
            retry = e.code == 429 or (method == "GET" and e.code >= 500)
            if retry and attempt + 1 < attempts:
                time.sleep(5 * (attempt + 1))
                continue
            raise APIError(e.code, message) from None
        except (urllib.error.URLError, TimeoutError):
            if method == "GET" and attempt + 1 < attempts:
                time.sleep(5 * (attempt + 1))
                continue
            raise
    raise RuntimeError("unreachable")


def enabled():
    # Each job receives the repository variable when its runner starts.
    if os.environ.get("CASA_SCHEDULER_ENABLED") != "1":
        return False
    try:
        return api("GET", "actions/variables/CASA_SCHEDULER_ENABLED").get("value") == "1"
    except APIError as e:
        if e.status in (403, 404):
            # The initial environment value remains the control fallback.
            return True
        raise


def read_json(path):
    data = api("GET", f"contents/{path}?ref=main")
    if data.get("encoding") == "base64" and data.get("content"):
        return json.loads(base64.b64decode(data["content"]))
    blob = api("GET", f"git/blobs/{data['sha']}")
    return json.loads(base64.b64decode(blob["content"]))


def state():
    return read_json("content/calendar.json"), read_json("data/posted-log.json")


def pending(calendar, log, now):
    log.setdefault("posts", {})
    due, future = [], []
    for item in queue(calendar):
        if already_logged(log, item):
            continue
        when = scheduled_at(item)
        if when > now:
            future.append(when)
        elif now - when <= LATE_LIMIT:
            due.append(item)
    return due, sorted(set(future))


def choose_wait(seconds):
    if seconds <= FINAL_WINDOW:
        return 0
    candidates = [w for w in WAITS if w * 60 + MARGIN <= seconds]
    return max(candidates) if candidates else 0


def active_runs(workflow):
    data = api("GET", f"actions/workflows/{workflow}/runs?per_page=100")
    return [run for run in data.get("workflow_runs", []) if run.get("status") != "completed"]


def competing(runs, current, parent=""):
    others = []
    for run in runs:
        rid = str(run["id"])
        if rid == str(current) or (parent and rid == str(parent)):
            continue
        if run.get("status") != "completed":
            others.append(run)
    return others


def dispatch(workflow, inputs=None):
    body = {"ref": "main"}
    if inputs:
        body["inputs"] = inputs
    try:
        result = api("POST", f"actions/workflows/{workflow}/dispatches", body)
    except (urllib.error.URLError, TimeoutError, APIError) as e:
        uncertain = not isinstance(e, APIError) or e.status >= 500
        if not uncertain or workflow != "scheduler.yml":
            raise
        # Check whether the successor was created despite a lost response.
        time.sleep(10)
        recent = api("GET", f"actions/workflows/{workflow}/runs?per_page=10").get("workflow_runs", [])
        current = os.environ["GITHUB_RUN_ID"]
        for run in recent:
            if run.get("display_title") == f"Scheduler after {current}":
                print(f"Found existing successor {run['id']}", flush=True)
                return run["id"]
        raise
    print(f"Dispatched {workflow}: {result}", flush=True)
    return result.get("workflow_run_id")


def publish():
    due, _ = pending(*state(), now_utc())
    if not due:
        print("Nothing due; publisher not dispatched.", flush=True)
        return False
    print("Due:", ", ".join(i["id"] for i in due), flush=True)
    run_id = dispatch("post.yml")
    wait_publisher(run_id)
    return True


def wait_publisher(run_id=None, timeout=480):
    deadline = time.time() + timeout
    time.sleep(8)
    while time.time() < deadline:
        if run_id:
            run = api("GET", f"actions/runs/{run_id}")
            if run.get("status") == "completed":
                print(f"Publisher {run_id}: {run.get('conclusion')}", flush=True)
                return
        else:
            if not active_runs("post.yml"):
                return
        time.sleep(10)
    print("Publisher still running; continuing to plan.", flush=True)


def sleep_until(target):
    while True:
        remaining = (target - now_utc()).total_seconds()
        if remaining <= 0:
            return
        time.sleep(min(remaining, 30))


def plan():
    output(go="0", continued="0")
    if not enabled():
        print("Scheduler disabled.")
        return
    current = os.environ["GITHUB_RUN_ID"]
    parent = os.environ.get("PARENT_RUN", "").strip()

    # The successor waits for its parent to finish before claiming the chain.
    if parent:
        for _ in range(30):
            p = api("GET", f"actions/runs/{parent}")
            if p.get("status") == "completed":
                break
            time.sleep(4)

    others = competing(active_runs("scheduler.yml"), current, parent)
    older = [r for r in others if int(r["id"]) < int(current)]
    if older:
        print("Another scheduler is active:", [r["id"] for r in older])
        return

    if active_runs("post.yml"):
        wait_publisher(timeout=120)

    now = now_utc()
    due, future = pending(*state(), now)
    if not due and not future:
        print("Calendar finished.")
        return

    if os.environ.get("PROBE") == "true":
        output(go="1", mode="probe", environment="casa-wait-2", target="")
        return

    if due:
        # Retry failures without occupying a runner. If another slot arrives
        # first, wait only until that slot.
        if future and (future[0] - now).total_seconds() <= 4 * 60:
            output(go="1", mode="final", environment="", target=future[0].isoformat())
        else:
            output(go="1", mode="retry", environment="casa-wait-4", target="")
        return

    target = future[0]
    seconds = (target - now).total_seconds()
    wait = choose_wait(seconds)
    if wait:
        output(go="1", mode="wait", environment=f"casa-wait-{wait}", target=target.isoformat())
    else:
        output(go="1", mode="final", environment="", target=target.isoformat())


def continue_chain():
    if not enabled():
        print("Scheduler disabled; chain stopped.")
        return
    current = os.environ["GITHUB_RUN_ID"]
    dispatch("scheduler.yml", {"parent": current})
    output(continued="1")


def tick():
    if not enabled():
        print("Scheduler disabled.")
        output(continued="1")
        return
    mode = os.environ.get("MODE", "")
    started = now_utc()

    try:
        if mode == "probe":
            # The publisher checks the calendar and clock, so this cannot
            # publish anything before its scheduled time.
            run_id = dispatch("post.yml")
            wait_publisher(run_id)
        elif mode in ("retry", "wait"):
            publish()
        elif mode == "final":
            due, _ = pending(*state(), now_utc())
            if due:
                publish()
            for index in range(3):
                if not enabled():
                    break
                now = now_utc()
                _, future = pending(*state(), now)
                if not future:
                    break
                target = future[0]
                seconds = (target - now).total_seconds()
                elapsed = (now - started).total_seconds()
                limit = FINAL_WINDOW if index == 0 and not due else GROUP_WINDOW
                if seconds > limit or elapsed + seconds > 22 * 60:
                    break
                print(f"Waiting until {target.astimezone(TZ).isoformat()}", flush=True)
                sleep_until(target)
                if not enabled():
                    break
                publish()
        else:
            raise RuntimeError(f"Unknown mode: {mode}")
    finally:
        # Keep the chain alive even if publishing or reading data failed.
        continue_chain()


def recover():
    others = competing(
        active_runs("scheduler.yml"),
        os.environ["GITHUB_RUN_ID"],
        os.environ.get("PARENT_RUN", "").strip(),
    )
    if others:
        print("Another scheduler is already active; no recovery needed.")
        return
    continue_chain()


if __name__ == "__main__":
    {"plan": plan, "tick": tick, "recover": recover}[sys.argv[1]]()
