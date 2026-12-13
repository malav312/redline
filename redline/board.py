"""Vercel Board operations. Dry runs print argv without invoking the CLI."""
import itertools
import json
import logging
import os
import re
import shlex
import signal
import subprocess

_dry_ids = itertools.count(1)
# Agent actions (claim, reply, complete, release) post as this Board profile, so a
# thread reads: intake by a person -> claimed by the Droid -> checked result.
AGENT = os.environ.get("REDLINE_AGENT", "redline-fixer")


def _board(*args, dry_run):
    command = ["vercel", "board", *args]
    if dry_run:
        print(shlex.join(command))
        return None
    # The vercel CLI hands off to a native child process; on a timeout, kill the whole
    # group, or the child keeps the pipe open and the wait never ends.
    proc = subprocess.Popen(command, text=True, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL,
                            start_new_session=True)
    try:
        out, _ = proc.communicate(timeout=45)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.communicate()
        raise
    if proc.returncode:
        raise subprocess.CalledProcessError(proc.returncode, command, out)
    return out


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
    _board("reply", "--as", AGENT, "--", task_id, text, dry_run=dry_run)
    return task_id


def claim(task_id, dry_run=False):
    _board("tasks", "claim", "--as", AGENT, task_id, dry_run=dry_run)
    return task_id


def complete(task_id, text, dry_run=False):
    _board("tasks", "complete", "--as", AGENT, "--", task_id, text, dry_run=dry_run)
    return task_id


def release(task_id, dry_run=False):
    _board("tasks", "release", "--as", AGENT, task_id, dry_run=dry_run)
    return task_id


def state(task_id):
    """The task's Board state (ready, claimed, completed), or None if it can't be read."""
    try:
        out = _board("read", task_id, dry_run=False) or ""
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return None
    match = re.search(r"board\.task=(\w+)", out)
    return match[1] if match else None
