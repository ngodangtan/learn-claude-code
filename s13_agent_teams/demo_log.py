#!/usr/bin/env python3
"""Run code.py with a log that explains each event in plain English.

code.py is not modified. Its own log lines stay as they are, and this file adds:
  - a "=>" line under each event, saying what just happened and why
  - a [model] line for each model call: who called, how long, what came back
  - a summary at the end

Used by ./run_s13.sh and by lab_runner.py.
"""

import builtins
import collections
import json
import re
import runpy
import sys
import threading
import time
from pathlib import Path

from anthropic.resources.messages import Messages

LESSON = Path(__file__).resolve().with_name("code.py")
ANSI = re.compile(r"\033\[[0-9;]*m")

TOOLS = {
    "bash": "runs a shell command",
    "read_file": "reads a file",
    "write_file": "writes a file",
    "edit_file": "edits a file",
    "glob": "looks for files",
    "create_task": "adds a task to the shared board",
    "update_task": "changes which tasks must finish first",
    "list_tasks": "looks at the shared board",
    "get_task": "reads one task from the board",
    "claim_task": "asks to own a task",
    "complete_task": "asks to mark its task as done",
    "spawn_teammate": "starts a new teammate",
    "list_teammates": "checks who is on the team",
    "send_message": "sends a message to another agent",
    "request_shutdown": "asks a teammate to stop",
    "request_plan": "asks a teammate for a plan first",
    "submit_plan": "sends its plan to Lead for approval",
    "review_plan": "approves or rejects a plan",
    "create_worktree": "makes a separate working copy for a task",
}

# {0}, {1}... are the groups of the pattern. The first match wins.
EVENTS = [(re.compile(pattern), text) for pattern, text in [
    (r"\[hook\] UserPromptSubmit", "Your message goes to Lead. Lead's turn starts."),
    (r"\[hook\] Stop", "Lead's turn is over. Any teammates keep working in the background."),
    (r"\[create\]", "A new task is on the shared board (a file in .tasks/)."),
    (r"\[update\]", "This task must wait until the tasks it depends on are done."),
    (r"\[claim\] .*\(owner: (.+)\)",
     "{0} now owns this task. A lock makes sure only one agent can get it."),
    (r"\[complete\]", "The task file now says completed. The runtime trusts this "
                      "status, not what the agent says."),
    (r"\[unblocked\]", "Everything it was waiting for is done. Any idle teammate can take it."),
    (r"\[teammate\] (\S+) spawned",
     "{0} runs in its own thread, with its own memory. Lead does not wait for it."),
    (r"\[teammate\] (\S+) finished", "{0}'s thread has ended."),
    (r"\[idle\] (\S+) claimed",
     "Nobody assigned this. {0} was idle and took the next ready task by itself."),
    (r"\[idle\] (\S+) resuming",
     "{0} stopped, but its task is not completed. The runtime sends it back to work."),
    (r"\[bus\] (\S+) -> (\S+): \(result\)", "{0} reports its result to {1}'s inbox."),
    (r"\[bus\] (\S+) -> (\S+): \(idle_notification\)",
     "{0} has nothing to do now. It stays alive and waits for mail or a ready task."),
    (r"\[bus\] (\S+) -> (\S+): \(plan_approval_request\)",
     "{0} asks for approval. It cannot change files until the plan is approved."),
    (r"\[bus\] (\S+) -> (\S+): \(plan_approval_response\)",
     "{0} sends the decision on the plan back to {1}."),
    (r"\[bus\] (\S+) -> (\S+): \(plan_request\)",
     "{0} wants to see a plan from {1} before any change."),
    (r"\[bus\] (\S+) -> (\S+): \(shutdown_request\)",
     "{0} asks {1} to stop. {1} finishes its current step first."),
    (r"\[bus\] (\S+) -> (\S+): \(shutdown_response\)", "{0} agrees to stop."),
    (r"\[bus\] (\S+) -> (\S+): \(error\)", "{0} hit an error and will stop."),
    (r"\[bus\] (\S+) -> (\S+):", "{0} puts a message in {1}'s inbox (a file in .mailboxes/)."),
    (r"\[protocol\] (\S+) -> (approved|rejected)",
     "The reply matches request {0}, so the request is now {1}."),
    (r"\[protocol\]", "This reply does not match an open request, so it is ignored."),
    (r"\[wake:", "You typed nothing. New mail arrived for Lead, so the runtime "
                 "starts a Lead turn."),
    (r"\[worktree\] created", "This task gets its own folder and git branch."),
    (r"\[worktree\] removed", "The folder is gone. The git branch is kept."),
    (r"\[permission\]", "This action may be risky. Type y to allow it, or n to refuse."),
    (r"\[all teammates shut down\]", "The team is empty. Type q to quit."),
]]

calls = collections.Counter()       # agent -> model calls that succeeded
tokens = collections.Counter()      # "in" / "out"
current = threading.local()         # agent running in this thread
lock = threading.RLock()
plain_print = builtins.print
prompt_open = False                 # the cursor is still on the "s13 >> " line


def caller_name(system) -> str:
    match = re.match(r"You are '([^']+)'", system if isinstance(system, str) else "")
    return match.group(1) if match else "Lead"


def explain(line: str) -> str | None:
    """Plain-English text for one log line of code.py, or None."""
    line = ANSI.sub("", line).strip()
    for pattern, text in EVENTS:
        match = pattern.match(line)
        if match:
            return text.format(*("Lead" if name == "lead" else name
                                 for name in match.groups()))
    match = re.match(r"\[hook\] (\w+)\(", line)
    if match and match.group(1) in TOOLS:
        return f"{getattr(current, 'agent', 'Lead')} {TOOLS[match.group(1)]}."
    return None


def log_print(*args, **kwargs):
    """print() that adds an explanation when it recognises an event."""
    global prompt_open
    if kwargs.get("file") not in (None, sys.stdout):
        return plain_print(*args, **kwargs)
    line = " ".join(map(str, args))
    with lock:
        # The user's Enter already ended the prompt line for UserPromptSubmit.
        if prompt_open and line and "UserPromptSubmit" not in line:
            plain_print()
        prompt_open = line.startswith("s13 >>")
        plain_print(*args, **kwargs)
        text = explain(line)
        if text:
            if sys.stdout.isatty():
                text = f"\033[36m{text}\033[0m"
            plain_print(f"      => {text}", flush=True)


def install():
    """Turn on the log. Call it before anything else wraps Messages.create."""
    original = Messages.create

    def create(self, **kwargs):
        agent = current.agent = caller_name(kwargs.get("system"))
        start = time.monotonic()
        response = original(self, **kwargs)
        seconds = time.monotonic() - start
        wanted = [block.name for block in response.content if block.type == "tool_use"]
        with lock:
            calls[agent] += 1
            tokens["in"] += response.usage.input_tokens
            tokens["out"] += response.usage.output_tokens
            print(f"  [model] {agent}: {seconds:.1f}s, "
                  + (f"wants to use {', '.join(wanted)}" if wanted
                     else "no tool needed, so this turn ends"))
        return response

    Messages.create = create
    builtins.print = log_print


def print_summary():
    print("\n--- Summary ---")
    print("Model calls: " + (", ".join(f"{agent} {count}"
                                       for agent, count in calls.items()) or "none"))
    print(f"Tokens: {tokens['in']:,} in, {tokens['out']:,} out")
    for path in sorted(Path(".tasks").glob("*.json")):
        task = json.loads(path.read_text(encoding="utf-8"))
        owner = f" ({task['owner']})" if task.get("owner") else ""
        print(f"Task: {task['subject']} - {task['status']}{owner}")


def run_lesson():
    try:
        runpy.run_path(str(LESSON), run_name="__main__")
    finally:
        print_summary()


if __name__ == "__main__":
    install()
    run_lesson()
