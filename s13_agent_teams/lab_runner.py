#!/usr/bin/env python3
"""Chạy code.py của bài 13 theo ba bài có hướng dẫn: 6a, 6b, 6c.

code.py được giữ nguyên. File này chỉ bọc lời gọi API và tạo sẵn task:
  - đếm request, tự dừng khi chạm ngân sách của bài (phòng model lặp vô hạn)
  - thử lại khi model quá tải

Thường được gọi qua ./run_s13.sh 6a | 6b | 6c
"""

import functools
import importlib.util
import os
import re
import runpy
import sys
import threading
import time
from pathlib import Path

import anthropic
import dotenv
from anthropic.resources.messages import Messages

LESSON = Path(__file__).resolve().with_name("code.py")
RETRY_WAITS = (5, 15)           # giây, giữa các lần thử lại
FINISH = (" Do not use bash. After writing the file, you must call "
          "complete_task with this task's ID. Then reply with one short sentence.")
QUIET_LEAD = (" When team events arrive, reply with one short sentence and "
              "call no tools.")

# tasks: (key, subject, description, các key phải xong trước)
LABS = {
    "6a": {
        "title": "Một teammate: đề xuất, xác nhận, làm việc, shutdown",
        "estimate": 11, "budget": 18,
        "tasks": [("hello", "Write hello.py",
                   "Create hello.py that prints 'Hello from alice'.", [])],
        "steps": [
            ("", "I want one teammate named alice to do {hello}, which is already "
                 "on the board. Propose this in two sentences and wait for my "
                 "confirmation."),
            ("", "Go ahead. Call spawn_teammate once with name alice and task_id "
                 "{hello}, then end your turn." + QUIET_LEAD),
            ("Khi thấy [complete] và [wake]:", "Shut down alice."),
        ],
    },
    "6b": {
        "title": "Hai teammate song song, người rảnh tự nhận task thứ ba",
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
        "title": "Duyệt plan: bạn là người quyết định",
        "estimate": 14, "budget": 20,
        "tasks": [("greet", "Write greet.py",
                   "Create greet.py with one function: greet(name).", [])],
        "steps": [
            ("", "I confirm one teammate. Call spawn_teammate once with name alice, "
                 "task_id {greet} and require_plan true. Then end your turn. When "
                 "the plan arrives, show it to me and wait for my decision."),
            ("Khi Lead đưa plan ra:",
             "Approve the plan with review_plan, then end your turn." + QUIET_LEAD),
        ],
    },
}


class BudgetReached(RuntimeError):
    pass


class Meter:
    """Đếm request của Lead lẫn mọi teammate."""

    def __init__(self, budget: int):
        self.budget = budget
        self.used = 0
        self.lock = threading.Lock()

    def take(self, who: str):
        with self.lock:
            if self.used >= self.budget:
                raise BudgetReached(
                    f"đã dùng hết {self.budget} request của bài này, nhập q để thoát")
            self.used += 1
            print(f"  [api] request {self.used}/{self.budget} ({who})")


def caller_name(system) -> str:
    match = re.match(r"You are '([^']+)'", system if isinstance(system, str) else "")
    return match.group(1) if match else "Lead"


def install_meter(meter: Meter):
    original = Messages.create

    def create(self, **kwargs):
        who = caller_name(kwargs.get("system"))
        for wait in (*RETRY_WAITS, None):
            meter.take(who)
            try:
                return original(self, **kwargs)
            except (anthropic.RateLimitError, anthropic.APIConnectionError,
                    anthropic.InternalServerError) as error:
                if wait is None:
                    raise
                print(f"  [api] {type(error).__name__}, thử lại sau {wait}s ({who})")
                time.sleep(wait)

    Messages.create = create
    anthropic.Anthropic = functools.partial(
        anthropic.Anthropic, max_retries=0, timeout=60)


def seed_tasks(lab: dict) -> dict[str, str]:
    """Tạo task bằng chính các hàm của bài học, trả về key -> task ID."""
    spec = importlib.util.spec_from_file_location("s13_seed", LESSON)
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
        print(f"Cách dùng: lab_runner.py {{{'|'.join(LABS)}}} <file .env> <model hoặc '' để dùng MODEL_ID>")
        return 1
    name, env_file, model = sys.argv[1:]

    dotenv.load_dotenv(env_file, override=True)
    model = model or os.environ.get("MODEL_ID", "")
    if not model:
        print("Chưa có MODEL_ID trong .env")
        return 1
    os.environ["MODEL_ID"] = model
    dotenv.load_dotenv = lambda *args, **kwargs: False  # code.py không nạp đè lại

    lab = LABS[name]
    print(f"\nBài {name}. {lab['title']}\nModel: {model}\n"
          f"Cần khoảng {lab['estimate']} request, tự dừng ở {lab['budget']}.")
    meter = Meter(lab["budget"])
    install_meter(meter)
    ids = seed_tasks(lab)

    print("\nNhập lần lượt, mỗi prompt trên một dòng:\n")
    for number, (when, prompt) in enumerate(lab["steps"], 1):
        print(f"{number}. {when}".rstrip())
        print(f"{prompt.format(**ids)}\n")
    print(f"{len(lab['steps']) + 1}. Khi mọi task đã xong: q\n")

    runpy.run_path(str(LESSON), run_name="__main__")
    print(f"\n[api] bài {name} đã dùng {meter.used} request")
    return 0


if __name__ == "__main__":
    sys.exit(main())
