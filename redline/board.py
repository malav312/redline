"""Vercel Board operations. Dry runs print argv without invoking the CLI."""
import itertools
import json
import logging
import re
import shlex
import subprocess

_dry_ids = itertools.count(1)


def _board(*args, dry_run):
    command = ["vercel", "board", *args]
    if dry_run:
        print(shlex.join(command))
        return None
    return subprocess.run(command, check=True, text=True, stdout=subprocess.PIPE,
                          stdin=subprocess.DEVNULL, timeout=120).stdout


def _task_id(output):
    try:
        data = json.loads(output)
    except ValueError:
        data = None
    if isinstance(data, dict):
        for obj in (data.get("task"), data, data.get("message"), data.get("root")):
            if isinstance(obj, dict):
                for key in ("task_id", "taskId", "id", "messageId"):
                    value = obj.get(key)
                    if type(value) in (str, int) and re.fullmatch(r"[\w-]+", str(value)):
                        return str(value)
    match = re.fullmatch(r"\s*#?(\d+)\s*", output) or re.search(
        r"(?im)^\s*(?:created task|task(?: created)?)(?: id)?[:\s]+#?(\d+)\b", output
    )
    if match:
        return match[1]
    logging.error("Unrecognized Board task output: %r", output)
    raise ValueError("Board did not return a recognizable task id")


def create_task(channel, title, dry_run=False):
    output = _board("tasks", "create", "--json", "--", channel, title, dry_run=dry_run)
    return f"dry-{next(_dry_ids)}" if dry_run else _task_id(output)


def reply(task_id, text, dry_run=False):
    _board("reply", "--", task_id, text, dry_run=dry_run)
    return task_id


def claim(task_id, dry_run=False):
    _board("tasks", "claim", task_id, dry_run=dry_run)
    return task_id


def complete(task_id, text, dry_run=False):
    _board("tasks", "complete", "--", task_id, text, dry_run=dry_run)
    return task_id


def release(task_id, dry_run=False):
    _board("tasks", "release", task_id, dry_run=dry_run)
    return task_id
