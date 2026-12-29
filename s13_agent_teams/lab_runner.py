#!/usr/bin/env python3
"""Run code.py from lesson 13 as three guided labs: 6a, 6b, 6c.

code.py is not modified. This file wraps the API calls and creates the tasks:
  - counts requests and stops at the lab budget, in case the model loops forever
  - retries when the model is overloaded
  - explains each event through demo_log.py

Usually started with ./run_s13.sh 6a | 6b | 6c
"""

import functools
import importlib.util
import os
import sys
import threading
import time

import anthropic
import dotenv
from anthropic.resources.messages import Messages

import demo_log

RETRY_WAITS = (5, 15)           # seconds between retries
FINISH = (" Do not use bash. After writing the file, you must call "
          "complete_task with this task's ID. Then reply with one short sentence.")
QUIET_LEAD = (" When team events arrive, reply with one short sentence and "
              "call no tools.")

# tasks: (key, subject, description, keys that must finish first)
LABS = {
    "6a": {
        "title": "One teammate: propose, confirm, work, shut down",
        "estimate": 11, "budget": 18,
        "tasks": [("hello", "Write hello.py",
                   "Create hello.py that prints 'Hello from alice'.", [])],
        "steps": [
            ("", "I want one teammate named alice to do {hello}, which is already "
                 "on the board. Propose this in two sentences and wait for my "
                 "confirmation."),
            ("", "Go ahead. Call spawn_teammate once with name alice and task_id "
                 "{hello}, then end your turn." + QUIET_LEAD),
            ("After you see [complete] and [wake]:", "Shut down alice."),
        ],
    },
    "6b": {
        "title": "Two teammates in parallel, an idle one takes the third task",
        "estimate": 15, "budget": 24,
        "tasks": [
            ("calc", "Write calc.py",
             "Create calc.py with two functions: add(a, b) and subtract(a, b).", []),
            ("convert", "Write convert.py",
             "Create convert.py with one function: km_to_miles(km).", []),
            ("usage", "Write USAGE.md",
             "Read calc.py and convert.py, then create USAGE.md with one example "
             "for each function.", ["calc", "convert"]),
        ],
        "steps": [
            ("", "I confirm a team of two. In one response call spawn_teammate "
                 "twice: alice with task_id {calc}, and bob with task_id {convert}. "
                 "Then end your turn. Do not assign {usage}: an idle teammate will "
                 "claim it." + QUIET_LEAD),
        ],
    },
    "6c": {
        "title": "Plan approval: you decide",
        "estimate": 14, "budget": 20,
        "tasks": [("greet", "Write greet.py",
                   "Create greet.py with one function: greet(name).", [])],
        "steps": [
            ("", "I confirm one teammate. Call spawn_teammate once with name alice, "
                 "task_id {greet} and require_plan true. Then end your turn. When "
                 "the plan arrives, show it to me and wait for my decision."),
            ("After Lead shows you the plan:",
             "Approve the plan with review_plan, then end your turn." + QUIET_LEAD),
        ],
    },
}


class BudgetReached(RuntimeError):
    pass


class Meter:
    """Counts requests from Lead and every teammate."""

    def __init__(self, budget: int):
        self.budget = budget
        self.used = 0
        self.lock = threading.Lock()

    def take(self, who: str):
        with self.lock:
            if self.used >= self.budget:
                raise BudgetReached(
                    f"this lab used all of its {self.budget} requests, type q to quit")
            self.used += 1
            print(f"  [api] request {self.used}/{self.budget} ({who})")


def install_meter(meter: Meter):
    original = Messages.create

    def create(self, **kwargs):
        who = demo_log.caller_name(kwargs.get("system"))
        for wait in (*RETRY_WAITS, None):
            meter.take(who)
            try:
                return original(self, **kwargs)
            except (anthropic.RateLimitError, anthropic.APIConnectionError,
                    anthropic.InternalServerError) as error:
                if wait is None:
                    raise
                print(f"  [api] {type(error).__name__}, retrying in {wait}s ({who})")
                time.sleep(wait)

    Messages.create = create
    anthropic.Anthropic = functools.partial(
        anthropic.Anthropic, max_retries=0, timeout=60)


def seed_tasks(lab: dict) -> dict[str, str]:
    """Create tasks with the lesson's own functions. Returns key -> task ID."""
    spec = importlib.util.spec_from_file_location("s13_seed", demo_log.LESSON)
    lesson = importlib.util.module_from_spec(spec)
    sys.modules["s13_seed"] = lesson
    spec.loader.exec_module(lesson)
    ids = {}
    for key, subject, description, _ in lab["tasks"]:
        ids[key] = lesson.create_task(subject, description + FINISH).id
    for key, _, _, blocked_by in lab["tasks"]:
        if blocked_by:
            lesson.update_task(ids[key], [ids[other] for other in blocked_by])
    return ids


def main() -> int:
    if len(sys.argv) != 4 or sys.argv[1] not in LABS:
        print(f"Usage: lab_runner.py {{{'|'.join(LABS)}}} <.env file> <model, or '' for MODEL_ID>")
        return 1
    name, env_file, model = sys.argv[1:]

    dotenv.load_dotenv(env_file, override=True)
    model = model or os.environ.get("MODEL_ID", "")
    if not model:
        print("No MODEL_ID in .env")
        return 1
    os.environ["MODEL_ID"] = model
    dotenv.load_dotenv = lambda *args, **kwargs: False  # keep code.py from overriding it

    lab = LABS[name]
    print(f"\nLab {name}. {lab['title']}\nModel: {model}\n"
          f"Needs about {lab['estimate']} requests, stops at {lab['budget']}.")
    demo_log.install()
    meter = Meter(lab["budget"])
    install_meter(meter)
    ids = seed_tasks(lab)

    print("\nEnter these one at a time, each prompt on one line:\n")
    for number, (when, prompt) in enumerate(lab["steps"], 1):
        print(f"{number}. {when}".rstrip())
        print(f"{prompt.format(**ids)}\n")
    print(f"{len(lab['steps']) + 1}. When all tasks are done: q\n")

    demo_log.run_lesson()
    return 0


if __name__ == "__main__":
    sys.exit(main())
