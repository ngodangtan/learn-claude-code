# s13: Agent Teams - Study Guide

A learner's guide based on [README.md](README.md) and [code.py](code.py). It explains the ideas and adds hands-on practice. Vietnamese version: [README.vi.md](README.vi.md).

**Contents**

- [Quick start](#quick-start)
- [Part 1. The problem](#part-1-the-problem)
- [Part 2. How each mechanism works](#part-2-how-each-mechanism-works)
  - [Which functions to read in code.py](#28-code-reading-path)
- [Part 3. Practice](#part-3-practice)
- [Part 4. Common problems](#part-4-common-problems)
- [Part 5. Check yourself](#part-5-check-yourself)

---

## Quick start

You do not need to study or run lessons 1-12 first.

### Model setup

This guide uses **Claude Haiku 5.5** through the Anthropic API. Create a `.env` file in the root of the repo with three lines:

```text
ANTHROPIC_API_KEY=your-anthropic-key
ANTHROPIC_BASE_URL=https://api.anthropic.com
MODEL_ID=claude-haiku-5-5
```

| Line | Meaning | Easy mistake |
|---|---|---|
| `ANTHROPIC_API_KEY` | A key from the [Claude Console](https://platform.claude.com/), starting with `sk-ant-` | No spaces around `=` |
| `ANTHROPIC_BASE_URL` | The address of the Anthropic API | Do not add `/v1/messages`, the library adds it |
| `MODEL_ID` | The [model ID](https://platform.claude.com/docs/en/models/haiku-5-5/overview) | Write `5-5`, not `5.5` |

You do not need to write `curl` commands or the `x-api-key` and `anthropic-version` headers. The `anthropic` library in `code.py` handles them.

Haiku 5.5 is a **paid** model: $0.10 per million input tokens and $0.50 per million output tokens (December 2026). In test runs, labs 6a, 6b and 6c together cost about $0.012, and the full demo about $0.02-0.03 each time. See what you have spent on the [Cost page](https://platform.claude.com/spending/cost).

`.env` is already in `.gitignore`. Do not commit your key or send it to anyone.

### Run

From the root of the repo:

```sh
./run_s13.sh
```

This starts the full demo. The [run_s13.sh](../run_s13.sh) script installs `.venv` if it is missing, creates a new demo directory in `~/s13-demos/`, and prints the prompts for you to copy.

| Command | What it does | Calls the model |
|---|---|---|
| `./run_s13.sh 1 en` to `5 en`, and `7 en` | Offline exercises from [Part 3](#part-3-practice) | No |
| `./run_s13.sh` | Full demo: Lead creates the tasks and splits the work | Yes |
| `./run_s13.sh 6a` | One teammate: propose, confirm, work, shut down | Yes |
| `./run_s13.sh 6b` | Two teammates in parallel, an idle one takes the next task | Yes |
| `./run_s13.sh 6c` | You approve a plan before the teammate may write files | Yes |
| `./run_s13.sh watch` | Shows the task board of the latest demo | No |

For the offline exercises, `en` runs the code in this guide. Without it, the script runs the Vietnamese version.

**Where to start?** Read Part 1 and Part 2, then follow the [checklist in Part 3](#what-order-should-i-follow).

Directories in `~/s13-demos/` are not deleted automatically. Remove them when you no longer need them.

---

## Part 1. The problem

### Why use several agents?

Suppose you ask one agent to refactor a whole backend: the configuration, the login and the tests. One agent can do it, but only one part at a time. As it goes on, the early details drift out of its context.

Splitting the work between agents is faster, but it raises new questions:

| Question | Mechanism that answers it | Section |
|---|---|---|
| Who decides how to split the work? | Lead proposes, the user confirms | 2.1 |
| Do the other agents remember earlier work? | Teammates live long and have their own `messages` | 2.2 |
| How do agents talk to each other? | [`MessageBus`](code.py#L852): one inbox file per agent | 2.3 |
| How does Lead know a result is ready? | The runtime wakes Lead | 2.4 |
| What if two agents want the same task? | Claiming inside a lock | 2.5 |
| What if two agents edit the same place? | Worktrees (optional) | 2.6 |
| How do we make an agent ask before editing? | The plan gate and `request_id` | 2.7 |

### The big picture

```text
        You
         │  request, confirmation
         ▼
   ┌───────────┐   spawn_teammate(task_id)    ┌──────────────────┐
   │   Lead    │ ───────────────────────────► │ Teammate (thread)│
   │           │ ◄─────────────────────────── │   WORK ⇄ IDLE    │
   └─────┬─────┘   result, idle_notification  └────────┬─────────┘
         │            through .mailboxes/              │
         │                                             │ claim / complete
         └──────────────►  .tasks/  ◄──────────────────┘
                     (shared task board)
```

Original course diagrams: [overview](images/agent-teams-overview.en.svg), [protocols](images/team-protocols-overview.en.svg).

### Terms to remember

- **Lead**: the agent that talks to you, splits the work and coordinates.
- **Teammate**: a helper agent that runs its own loop in its own thread.
- **WORK** and **IDLE**: the two states of a teammate. WORK means it is working. IDLE means it is free and waiting for work, see [What is IDLE?](#what-is-idle)
- **Runtime** (or harness): the Python code around the model. It runs tools, delivers messages and holds locks. The model does none of this itself.
- **Task**: a JSON file in `.tasks/` with:
  - `status`: `pending` → `in_progress` → `completed`
  - `owner`: who holds the task
  - `blockedBy`: the tasks that must finish first
  - `worktree`: its own working directory, if it has one

> **The most important idea in this lesson:** a teammate is not a new kind of agent. It is still the loop "call the model → run tools → call the model". The difference is that when it runs out of work, it **does not exit**. It waits.

---

## Part 2. How each mechanism works

Names in parentheses are functions or classes in `code.py`. This part is for reading only. The steps to run are in [Part 3](#part-3-practice).

### 2.1. Lead proposes, you confirm

Every extra agent costs more and is one more agent that can edit files. So Lead's system prompt ([`PROMPT_SECTIONS["teams"]`](code.py#L629)) tells it to propose a team first and wait for your agreement before calling [`spawn_teammate`](code.py#L1442).

This is a **rule in the prompt**, not a barrier in the code. The model usually follows it, but nothing guarantees that. Compare it with the plan gate in section 2.7, which the code enforces.

### 2.2. The life of a teammate

| | Subagent (s06) | Teammate (s13) |
|---|---|---|
| Lifetime | Used once | `WORK → IDLE → WORK` until shutdown |
| Context | For one job only | Kept across jobs |
| Communication | Returns one result | Sends and receives many messages |

The main loop ([`TeammateRuntime.run`](code.py#L1362)), shortened:

```python
state = "continue"
while state != "stop":
    if state == "idle" and not self.wait_for_work():
        break
    state = self.work()
```

**The WORK phase** ([`work`](code.py#L1277)) handles the inbox, calls the model once, and returns one of three states:

| Returns | When |
|---|---|
| `"continue"` | The model called tools. Run them, then loop again |
| `"idle"` | The model called no tools, so this round of work is over |
| `"stop"` | A valid shutdown request arrived, or the API call failed |

**The IDLE phase** ([`wait_for_work`](code.py#L1328)) looks for work in this exact order:

1. **The inbox.** Messages are handled first.
2. **Its own unfinished task** ([`resumable_task`](code.py#L1139)).
3. **A ready task on the board**, which it claims itself ([`claim_next_task`](code.py#L1145)).
4. If there is nothing, it tries again. Each round waits up to 2 seconds for mail ([`IDLE_SCAN_INTERVAL`](code.py#L1122)).

The inbox comes first because shutdown requests, plan decisions and instructions from Lead must take effect before the teammate takes more work. Unfinished work comes before new work so that no task is left half done.

If a teammate ends with an unfinished task, [`release_teammate_assignment`](code.py#L473) sets the task back to `pending` so someone else can take it.

#### What is IDLE?

*Idle* means "free and waiting". A teammate in IDLE has finished its current round of work but is **still alive** and ready to continue.

Think of an employee who has just finished a job. They have not quit. They sit at their desk and keep an eye on their mail and the shared task board. When mail or a new task arrives, they start right away.

| | WORK | IDLE | Shut down |
|---|---|---|---|
| Thread | Running | Still running, mostly asleep | Ended |
| Calls the model | Yes, uses tokens | **No, uses no tokens** | No |
| Remembers earlier work (`messages`) | Yes | Yes | Lost |
| Takes new work | After the current round | Yes | No, you need a new teammate |

**When does it enter IDLE?** When the model answers without calling any tool. [`work`](code.py#L1277) then returns `"idle"` and the teammate sends an `idle_notification` to Lead.

**When does it leave IDLE?** In one of three cases:

- There is mail in its inbox, such as more work from Lead: back to WORK.
- There is a task to do, either its own unfinished one or a new one it claimed: back to WORK.
- A valid `shutdown_request` arrives: it ends for good.

In the log, alice entering and leaving IDLE looks like this:

```text
[bus] alice -> lead: (idle_notification) Waiting for more work.    ← enters IDLE
[idle] alice claimed task_b07f5180: Write USAGE.md                 ← takes a task, back to WORK
```

Three common misunderstandings:

- **IDLE does not mean the task is done.** The model may stop calling tools and forget [`complete_task`](code.py#L311). The runtime then sends it back to work, and the log shows `[idle] ... resuming`.
- **IDLE is not shutdown.** The teammate keeps waiting until it gets work, is asked to stop, or you quit the program.
- **Waiting for plan approval is not quite IDLE.** The teammate also waits inside [`wait_for_work`](code.py#L1328), but its status is `waiting_approval`. It only reads its inbox and does not claim new tasks.

### 2.3. MessageBus: a mailbox for each agent

Lead and the teammates do not share `messages`. If they did, one agent's tool results would leak into another agent's reasoning. Instead, each agent has a file `.mailboxes/<name>.jsonl` with one message per line:

```json
{"from": "alice", "to": "lead", "content": "Done", "type": "result", "metadata": {}}
```

| Function | What it does |
|---|---|
| [`send`](code.py#L876) | Adds a line to the receiver's inbox, then notifies anyone who is waiting |
| [`peek`](code.py#L893) | Checks for mail without taking it out |
| [`read_inbox`](code.py#L889) | Reads all messages, then **deletes the file** |
| [`wait_for_messages`](code.py#L898) | Sleeps until mail arrives or time runs out |

Reading deletes the messages, so each inbox should have only one reader. For Lead, that reader is [`consume_lead_inbox`](code.py#L970).

### 2.4. The runtime wakes Lead

Lead has **no** `check_inbox` tool. If it had one, the model would have to keep asking "any mail yet?", which wastes tokens and time. Instead, [`wait_for_cli_event`](code.py#L1850) watches your keyboard and Lead's inbox at the same time:

```text
a teammate sends a message
  → wait_for_cli_event sees mail in the inbox
  → consume_lead_inbox takes the messages and updates the protocol state
  → format_team_events joins them into "[Team events] ..."
  → they are added to history and a new Lead turn runs
```

On screen you see `[wake: 2 team event(s) -> new turn]`.

There are often 2 events, because a teammate sends two messages with different meanings after each round of work:

- `result`: "What did I do?"
- `idle_notification`: "I am free and can take more work."

### 2.5. Claiming a task: seeing it is not owning it

Finding a task and taking it are two separate steps:

- [`scan_unclaimed_tasks`](code.py#L1125) only **lists** tasks that are `pending`, have no owner and are not blocked. The list can be out of date right after it is read.
- [`claim_task`](code.py#L281) is the step that **decides**. It checks every condition again and then writes the new owner, all inside [`task_store_lock`](code.py#L71).

Without the lock, this could happen:

```text
alice reads: task is pending
                              bob reads: task is pending
alice writes: owner = alice
                              bob writes: owner = bob     ← overwrites, both do the work
```

[`task_store_lock`](code.py#L71) has two layers: an `RLock` for threads in the same program, and a file lock (`fcntl.flock`) for separate programs that share `.tasks/`.

A teammate can hold only one task at a time, and only the owner of a task can call [`complete_task`](code.py#L311) on it.

### 2.6. Worktrees: a separate directory for a task

When two teammates might edit the same file, Lead calls [`create_worktree(name, task_id)`](code.py#L489). The runtime creates the directory `.worktrees/<name>` on branch `wt/<name>` and ties it to the task.

When a teammate claims that task, [`teammate_assignments`](code.py#L66) records the working directory. From then on, the teammate's `bash`, `read_file`, `write_file`, `edit_file` and `glob` run there. The teammate does not need to know about worktrees at all. Before it has claimed a task, these tools return an error.

Three things to remember:

- **It is not a sandbox.** Shell commands can still reach everything the program can reach.
- **It does not commit or merge for you.** The code stays in the worktree until you deal with it.
- **The model cannot remove a worktree.** [`remove_worktree`](code.py#L568) is only for the host code, and it refuses if there are uncommitted changes.

### 2.7. Protocols with a `request_id`

Free text is fine for everyday messages. For "you may do this" and "please stop", guessing the meaning from words is too risky. These two cases use typed messages with a request ID, stored in [`pending_requests`](code.py#L934).

**Shutdown** (Lead asks, the teammate answers):

```text
Lead      ── shutdown_request  (req_123) ──►  teammate
Lead      ◄── shutdown_response (req_123) ──  teammate, then its thread ends
```

**Plan approval** (the teammate asks, Lead answers):

```text
teammate  ── plan_approval_request  (req_456, plan) ──►  Lead
teammate  ◄── plan_approval_response (req_456, yes/no) ──  Lead
```

[`match_response`](code.py#L944) accepts an answer only if the ID, the type and the sender are right and the request is still `pending`. A stray or repeated answer therefore changes nothing.

**The plan gate** is in [`_run_teammate_tool`](code.py#L1038):

| State | Read files | `bash`, `write_file`, `edit_file` |
|---|---|---|
| `not_required` | Allowed | Allowed |
| `required`, `pending`, `rejected` | Allowed | **Blocked** |
| `approved` | Allowed | Allowed |

This is a real barrier: even if the model calls `write_file`, the code does not run it. The approval also belongs to that one task. If the teammate changes tasks, it must ask again.

### 2.8. Code reading path

`code.py` is about 1,900 lines long, but the core of lesson 13 is only about 20 functions. Read them in the four stages below, not from top to bottom. Line numbers may shift if `code.py` is updated. If so, search by function name. Click a function or variable name to open its line in `code.py`.

**How to read each stage:** follow the numbers and pay attention to the last column. Each stage ends with a question. Try to answer it before reading the answer right below it.

#### Stage 1. How a teammate lives

This is the most important stage.

| # | Function | What it does | What to look for |
|---|---|---|---|
| 1 | [`agent_loop`](code.py#L1796) | Lead's loop | Same as earlier lessons: call the model, run tools, repeat until the model calls no tools. Read it to compare with [`work`](code.py#L1277) |
| 2 | [`spawn_teammate_thread`](code.py#L1398) | Creates a teammate | It claims the task **first** and starts the thread **after**. If the claim fails, no teammate is created |
| 3 | [`TeammateRuntime.run`](code.py#L1362) | The WORK/IDLE life cycle | It is just one short `while` loop. Also read the `finally` block: however the teammate ends, its unfinished task is given back |
| 4 | [`TeammateRuntime.work`](code.py#L1277) | The WORK phase, **one** model turn | The first step reads the inbox. Find the three `return` values: `"continue"`, `"idle"`, `"stop"` |
| 5 | [`TeammateRuntime.wait_for_work`](code.py#L1328) | The IDLE phase | The order of the `if` blocks is the order of priority: inbox, unfinished task, new task |

The key difference is between functions 1 and 4. [`agent_loop`](code.py#L1796) runs straight through until the work is done. [`work`](code.py#L1277) runs one turn and hands control back to [`run`](code.py#L1362), so the teammate can read its inbox **between two model calls**. That is how it can receive a shutdown request in the middle of a job.

**Question:** if you removed [`wait_for_work`](code.py#L1328) and let [`run`](code.py#L1362) exit on `"idle"`, which idea from lesson s06 would a teammate become?

**Answer:** a **subagent**: it does one job and disappears. You would lose three things:

- **Memory:** `messages` is lost with the thread. The next job needs a new teammate and a full explanation again.
- **Taking work by itself:** nobody is waiting, so a task that becomes unblocked must wait for Lead to assign it.
- **Getting mail after a job:** if Lead asks for a fix, [`run_send_message`](code.py#L1458) only reports `Teammate 'alice' is not active`.

So [`wait_for_work`](code.py#L1328) is the part that turns a subagent into a teammate.

#### Stage 2. Sharing work without collisions

| # | Function | What it does | What to look for |
|---|---|---|---|
| 6 | [`claim_task`](code.py#L281) | Takes a task | All the checks and the [`save_task`](code.py#L205) call are inside **the same** [`with task_store_lock()`](code.py#L71) block. That is why two agents can never take the same task |
| 7 | [`claim_next_task`](code.py#L1145) | A free teammate looks for work | The `for` loop tries tasks one by one. A task it just saw may already be taken, so it tries the next |
| 8 | [`complete_task`](code.py#L311) | Finishes a task | It checks the owner, checks that any plan was approved, then finds tasks that are now unblocked and prints `[unblocked]` |

The core of [`claim_task`](code.py#L281), shortened:

```python
with task_store_lock():                 # only one agent at a time from here
    task = load_task(task_id)           # read again, do not trust old data
    if task.status != "pending":
        return "... cannot claim"       # someone else took it
    if not can_start(task_id):
        return "Blocked by: ..."        # other tasks must finish first
    task.owner = owner
    task.status = "in_progress"
    save_task(task)                     # write before releasing the lock
```

**Question:** [`scan_unclaimed_tasks`](code.py#L1125) already keeps only `pending` tasks. Why does [`claim_task`](code.py#L281) check again?

**Answer:** because the list may be out of date. There is a gap between listing and claiming:

```text
alice: scan_unclaimed_tasks  → sees that task X is pending
bob:   scan_unclaimed_tasks  → also sees that task X is pending
alice: claim_task(X)         → "Claimed ..."
bob:   claim_task(X)         → "Task X is in_progress, cannot claim"
```

[`claim_task`](code.py#L281) reads the file again **while holding the lock**, so bob sees the latest status and is refused. Without this second check, bob would overwrite alice and both would do the same work. Nothing breaks for bob: the `for` loop in [`claim_next_task`](code.py#L1145) simply tries the next task.

#### Stage 3. Messages and waking Lead

| # | Function | What it does | What to look for |
|---|---|---|---|
| 9 | [`MessageBus.send`](code.py#L876) | Sends a message | It adds one JSON line to a file, then calls `notify_all()` to wake whoever is waiting |
| 10 | [`MessageBus.wait_for_messages`](code.py#L898) | Waits for mail | `_changed.wait(...)` really sleeps. It uses no CPU and does not call the model |
| 11 | [`wait_for_cli_event`](code.py#L1850) | Waits for your typing **or** mail for Lead | It returns `"user"`, `"wake"` or `"quit"` |
| 12 | [`__main__`](code.py#L1868) | The main loop of the program | The `"user"` and `"wake"` branches start differently, but both add to `history` and then call [`agent_loop`](code.py#L1796) |

**Question:** Lead has no `check_inbox` tool. So which line puts alice's result into Lead's `history`?

**Answer:** the `"wake"` branch in [`__main__`](code.py#L1868):

```python
inbox = consume_lead_inbox()
history.append({
    "role": "user",
    "content": format_team_events(inbox),
})
```

Alice's result is added with `"role": "user"`, just like a message you typed. The only difference is that it starts with `[Team events]`. To the model, this is a normal turn in the conversation. The runtime watches the mailbox, so the model never has to ask.

#### Stage 4. Asking for permission and shutting down

This is the hardest stage, so leave it for last.

| # | Function | What it does | What to look for |
|---|---|---|---|
| 13 | [`_run_teammate_tool`](code.py#L1038) | Runs tools for a teammate | The plan gate is at the very top, **before** the tool runs. If blocked, it returns a `Blocked: ...` string for the model to read |
| 14 | [`match_response`](code.py#L944) | Matches an answer to its request | Four `if` checks in a row: does the ID exist, is the type right, is the sender right, is it still `pending` |

Then follow two flows. Each table is a chain of functions, read from top to bottom.

**Plan approval**

| Step | Who runs it | Function | What it does |
|---|---|---|---|
| 1 | Teammate | [`_teammate_submit_plan`](code.py#L1011) | Creates a `request_id`, closes the gate (`pending`) |
| 2 | Lead | [`run_review_plan`](code.py#L1492) | Records `approved` or `rejected`, sends the answer |
| 3 | Teammate | [`apply_plan_response`](code.py#L1060) | Checks the ID, opens the gate if approved |

**Shutdown**

| Step | Who runs it | Function | What it does |
|---|---|---|---|
| 1 | Lead | [`run_request_shutdown`](code.py#L1465) | Creates a `request_id`, sends the request |
| 2 | Teammate | [`apply_shutdown_request`](code.py#L1091) | Checks that the request is real |
| 3 | Teammate | [`TeammateRuntime.handle_inbox`](code.py#L1248) | Sends `shutdown_response`, returns `True` to stop |
| 4 | Lead | [`match_response`](code.py#L944) | Marks the request as `approved` |

**Question:** Lead approves the plan for task A, but by then alice has moved to task B. Which condition in [`run_review_plan`](code.py#L1492) catches this?

**Answer:** this one:

```python
if (state.work_version != work_version or state.task_id != task_id):
    return f"Request {request_id} belongs to an earlier assignment"
```

When alice submits a plan, the request records two things: `task_id`, the task she holds, and `work_version`, a number that goes up each time she takes or releases a task. At review time, both are compared with the current values. If either one differs, the review is refused.

In practice, alice can hardly move from A to B while waiting for approval: the gate blocks [`complete_task`](code.py#L311), and [`wait_for_work`](code.py#L1328) does not claim new tasks. A more likely case is that alice submits a plan while she holds **no task**, and only then calls [`claim_task`](code.py#L281). At that point [`advance_assignment_version`](code.py#L92) raises `work_version` and sets the gate back to `required`. If Lead approves the old plan, it is refused, and alice must submit a new plan for the task she now holds.

This condition is the last line of defence. It keeps an old approval from opening the gate for different work.

#### Four variables to know

The functions above share a few global variables. Look them up here:

| Variable | What it holds |
|---|---|
| [`active_teammates`](code.py#L915) | Teammate name → `working`, `waiting_approval`, `idle` or `stopping` |
| [`teammate_assignments`](code.py#L66) | Teammate name → the task it holds and its working directory |
| [`plan_gates`](code.py#L916) | Teammate name → the state of its plan gate |
| [`pending_requests`](code.py#L934) | `request_id` → a shutdown or plan approval request |

#### What you can skip for now

- **Basic tools** ([`run_bash`](code.py#L672), [`run_read`](code.py#L693), [`run_write`](code.py#L704)...), **hooks** and **permission checks**: covered in earlier lessons.
- **Tool definitions** ([`TOOLS`](code.py#L1658), [`TEAMMATE_TOOLS`](code.py#L1589)): these are JSON descriptions. Skim them to see which tools Lead and the teammates have.
- **Worktrees** ([`create_worktree`](code.py#L489), [`remove_worktree`](code.py#L568)): an advanced topic. Read them after the four stages.

---

## Part 3. Practice

Exercises 1 to 5 and 7 run offline: no API key, no cost, and all data stays in a temporary directory. Exercise 6 uses Claude Haiku 5.5, so it needs `.env` and a little credit.

For a one-page overview of what each command does, see [PRACTICE.md](PRACTICE.md).

### What order should I follow?

Finish Part 2, then work through this list and tick each item when you are done. The stage in parentheses is the part of the [code reading path](#28-code-reading-path) to review first:

- [ ] `./run_s13.sh 3 en`: [the life of a teammate](#exercise-3-the-full-life-of-a-teammate), the most important one, so do it first (stage 1)
- [ ] `./run_s13.sh 1 en`: [two agents, one task](#exercise-1-two-agents-want-one-task) (stage 2)
- [ ] `./run_s13.sh 2 en`: [mailboxes](#exercise-2-look-inside-a-mailbox) (stage 3)
- [ ] `./run_s13.sh 4 en`: [the plan gate](#exercise-4-the-plan-gate) (stage 4)
- [ ] `./run_s13.sh 6a`: [one teammate with a real model](#lab-6a-one-teammate)
- [ ] `./run_s13.sh 6b`: [two teammates in parallel](#lab-6b-two-teammates-in-parallel)
- [ ] `./run_s13.sh 6c`: [you approve the plan](#lab-6c-plan-approval)
- [ ] `./run_s13.sh`: [the full demo](#the-full-demo)
- [ ] `./run_s13.sh 5 en` and `7 en`: [worktrees](#exercise-5-worktrees) and [reading tests](#exercise-7-read-the-tests), the advanced part

### How do I do an offline exercise?

1. **Open a terminal** in the root of the repo, where `run_s13.sh` is. Type `ls run_s13.sh` to check. If it prints the file name, you are in the right place.
2. **Run the command** for the exercise. The first run installs libraries, so it takes a little longer.
3. **Compare the output** with "You will see". IDs such as `task_e24d7916` or `req_357989` are random, so yours will differ.
4. **Open the function** named in the exercise in `code.py` and find the lines that produced the output.
5. **Change something and run again.** Open "Code for this exercise", edit it directly in this `GUIDE.md` file, save, and run the same command. The script reads the code from this file. When you are done, undo your change (Cmd+Z) and save again.

The offline exercises borrow [`load_lesson`](../tests/test_agent_teams_runtime.py#L41) from `tests/`, which loads `code.py` with a fake Anthropic library.

### From a log line to its function

In any exercise, when you see one of these lines, open the function that prints it:

| Log line | Printed by |
|---|---|
| `[teammate] ... spawned` | [`spawn_teammate_thread`](code.py#L1398) |
| `[claim]` | [`claim_task`](code.py#L281) |
| `[complete]`, `[unblocked]` | [`complete_task`](code.py#L311) |
| `[bus]` | [`MessageBus.send`](code.py#L876) |
| `[idle] ... claimed`, `[idle] ... resuming` | [`TeammateRuntime.wait_for_work`](code.py#L1328) |
| `[protocol]` | [`match_response`](code.py#L944) |
| `[wake: ...]` | [`__main__`](code.py#L1868) |
| `[teammate] ... finished` | [`TeammateRuntime.run`](code.py#L1362) |

### Exercise 1. Two agents want one task

**Goal:** see safe claiming and `blockedBy` at work (section 2.5).

**Step 1. Run**

```sh
./run_s13.sh 1 en
```

**Step 2. You will see**

```text
Ready: ['config']                                         ← tests is blocked, so it is not listed
  [claim] config -> in_progress (owner: alice)
alice -> Claimed task_e24d7916 (config)                   ← alice gets it
bob -> Task task_e24d7916 is in_progress, cannot claim    ← bob is later and is refused
  [complete] config
  [unblocked] tests                                       ← config is done, tests opens up
Completed task_e24d7916 (config)
Unblocked: tests
Ready: ['tests']
```

Sometimes bob is faster than alice. What never changes is that only **one** of them gets the task.

**Step 3. Open the code:** [`claim_task`](code.py#L281). Find the line that produces `cannot claim`, and check that it is inside the [`with task_store_lock()`](code.py#L71) block.

**Step 4. Change it and run again:** let someone who is not the owner complete the task. Add this line right **before** `print(s.complete_task(config.id, owner))`:

```python
print("carol ->", s.complete_task(config.id, "carol"))
```

You will see `carol -> Task ... is owned by alice, not carol; cannot complete`.

**You are done when** you can answer: why does bob not overwrite alice?

<details>
<summary>Code for this exercise</summary>

<!-- practice:1 -->
```sh
.venv/bin/python - <<'E'
import sys, tempfile, threading
from pathlib import Path
sys.path.insert(0, "tests")
from test_agent_teams_runtime import load_lesson
s = load_lesson(Path(tempfile.mkdtemp()))

config = s.create_task("config")
tests = s.create_task("tests")
s.update_task(tests.id, [config.id])          # tests must wait for config
print("Ready:", [t.subject for t in s.scan_unclaimed_tasks()])

def grab(name):
    print(name, "->", s.claim_task(config.id, name))
threads = [threading.Thread(target=grab, args=(n,)) for n in ("alice", "bob")]
for t in threads: t.start()
for t in threads: t.join()

owner = s.load_task(config.id).owner
print(s.complete_task(config.id, owner))
print("Ready:", [t.subject for t in s.scan_unclaimed_tasks()])
E
```

</details>

### Exercise 2. Look inside a mailbox

**Goal:** see that reading deletes the mail, and that waiting does not need constant asking (sections 2.3 and 2.4).

**Step 1. Run**

```sh
./run_s13.sh 2 en
```

**Step 2. You will see**

```text
  [bus] alice -> lead: (result) Config done
  [bus] alice -> lead: (idle_notification) Waiting for more work.
Inbox file:                                               ← just a text file, one JSON per line
{"from": "alice", "to": "lead", "content": "Config done", "type": "result", ...}
{"from": "alice", "to": "lead", "content": "Waiting for more work.", "type": "idle_notification", ...}

Lead will see:                                            ← the text that really goes to the model
[Team events]
[result] alice: Config done
[idle_notification] alice: Waiting for more work.
Any mail left? False                                      ← the file is deleted after reading
  [bus] lead -> alice: (message) New work
alice woke up after 0.5 seconds, not 5                    ← wakes as soon as mail arrives
```

**Step 3. Open the code:** [`MessageBus.send`](code.py#L876) and [`MessageBus.wait_for_messages`](code.py#L898). Find the pair `notify_all()` and `_changed.wait(...)`: one side wakes, the other side sleeps.

**Step 4. Change it and run again:** change `threading.Timer(0.5,` to `threading.Timer(3,`. The last line becomes `alice woke up after 3.0 seconds`. Alice wakes when the mail arrives, not on a fixed schedule.

**You are done when** you can answer: why should each inbox have only one reader?

<details>
<summary>Code for this exercise</summary>

<!-- practice:2 -->
```sh
.venv/bin/python - <<'E'
import sys, tempfile, threading, time
from pathlib import Path
sys.path.insert(0, "tests")
from test_agent_teams_runtime import load_lesson
s = load_lesson(Path(tempfile.mkdtemp()))

s.BUS.send("alice", "lead", "Config done", "result")
s.BUS.send("alice", "lead", "Waiting for more work.", "idle_notification")
print("Inbox file:\n" + (s.MAILBOX_DIR / "lead.jsonl").read_text())
print("Lead will see:\n" + s.format_team_events(s.consume_lead_inbox()))
print("Any mail left?", s.BUS.peek("lead"))

threading.Timer(0.5, s.BUS.send, ("lead", "alice", "New work")).start()
start = time.monotonic()
s.BUS.wait_for_messages("alice", timeout=5)
print(f"alice woke up after {time.monotonic() - start:.1f} seconds, not 5")
E
```

</details>

### Exercise 3. The full life of a teammate

**Goal:** see `WORK → IDLE → takes a task by itself → shutdown` (section 2.2). This is the most important exercise.

**Step 1. Run** (takes about 5 seconds)

```sh
./run_s13.sh 3 en
```

**Step 2. You will see**

```text
  [claim] config -> in_progress (owner: alice)            ← WORK: takes the first task
  [teammate] alice spawned as dev
[hook] complete_task(['task_9b245b7b'])
  [complete] config
  [bus] alice -> lead: (result) Done.
  [bus] alice -> lead: (idle_notification) Waiting for more work.
--- alice: {'alice': 'idle'} | adding a new task, ...     ← IDLE: free, but still alive
  [claim] docs -> in_progress (owner: alice)
  [idle] alice claimed task_2ce4a628: docs                ← takes it herself, nobody assigned it
[hook] complete_task(['task_2ce4a628'])
  [complete] docs
  [bus] alice -> lead: (result) Done.
  [bus] alice -> lead: (idle_notification) Waiting for more work.
--- requesting shutdown
  [bus] lead -> alice: (shutdown_request) ...
  [bus] alice -> lead: (shutdown_response) ...            ← answers first, then stops
  [teammate] alice finished
  [protocol] req_357989 -> approved
--- still alive: {}                                       ← nobody is left
```

**Step 3. Open the code:** read [`TeammateRuntime.run`](code.py#L1362), then [`TeammateRuntime.work`](code.py#L1277), then [`TeammateRuntime.wait_for_work`](code.py#L1328). For each log line above, try to name the function that prints it. The answers are in [From a log line to its function](#from-a-log-line-to-its-function).

**Step 4. Change it and run again:** put a `#` in front of `s.create_task("docs")`. Predict the output before you run it. The four lines about `docs` and the two `[bus]` lines after them disappear: alice stays IDLE until she is asked to shut down.

**You are done when** you can answer: why does alice not exit after finishing `config`?

<details>
<summary>Code for this exercise</summary>

<!-- practice:3 -->
```sh
.venv/bin/python - <<'E'
import sys, tempfile, time
from types import SimpleNamespace as NS
from pathlib import Path
sys.path.insert(0, "tests")
from test_agent_teams_runtime import load_lesson
s = load_lesson(Path(tempfile.mkdtemp()))

def fake_model(messages, **_):
    """Complete any task it sees, otherwise say Done."""
    last = messages[-1]["content"]
    if isinstance(last, str) and "task task_" in last:
        task_id = "task_" + last.split("task task_")[1][:8]
        return NS(content=[NS(type="tool_use", id="1", name="complete_task",
                              input={"task_id": task_id})])
    return NS(content=[NS(type="text", text="Done.")])
s.client.messages.create = fake_model

first = s.create_task("config")
s.spawn_teammate_thread("alice", "dev", "Do the task.", first.id)
time.sleep(1)
print("--- alice:", s.active_teammates, "| adding a new task, assigned to nobody")
s.create_task("docs")
time.sleep(3)
print("--- requesting shutdown")
s.run_request_shutdown("alice")
time.sleep(1)
s.consume_lead_inbox()
print("--- still alive:", s.active_teammates)
E
```

</details>

### Exercise 4. The plan gate

**Goal:** see the code really block a tool, not just ask nicely in the prompt (section 2.7).

**Step 1. Run**

```sh
./run_s13.sh 4 en
```

**Step 2. You will see** (the left column is the state of the gate)

```text
 required | write_file: Blocked: plan status is required. ...   ← no plan yet: blocked
  pending | submit_plan: Plan submitted (req_832651). ...
  pending | write_file: Blocked: plan status is pending. ...    ← waiting for approval: still blocked
Plan approved (req_832651)
 approved | write_file: Wrote 5 bytes to calc.py                ← approved: the file is written
```

There are also `[hook]` and `[bus]` lines in between. Notice that the two blocked calls have **no** `[hook] write_file` line, because the tool never ran.

**Step 3. Open the code:** [`_run_teammate_tool`](code.py#L1038). Find `Blocked: plan status is` and check that it comes before `handler(**block.input)`.

**Step 4. Change it and run again:** change `approve=True` to `approve=False`. The last line becomes `rejected | write_file: Blocked: plan status is rejected`. To write the file, the teammate must call [`submit_plan`](code.py#L1011) again and get it approved.

**You are done when** you can answer: what happens if the model ignores the instructions and keeps calling `write_file`?

<details>
<summary>Code for this exercise</summary>

<!-- practice:4 -->
```sh
.venv/bin/python - <<'E'
import sys, tempfile
from types import SimpleNamespace as NS
from pathlib import Path
sys.path.insert(0, "tests")
from test_agent_teams_runtime import load_lesson
s = load_lesson(Path(tempfile.mkdtemp()))

task = s.create_task("calc")
s.active_teammates["alice"] = "working"
s.plan_gates["alice"] = "required"
s.claim_task(task.id, "alice")
alice = s.TeammateRuntime("alice", "dev", "Work", task.id, True)

def call(tool, **args):
    output = s._run_teammate_tool("alice", NS(name=tool, input=args), alice.handlers)
    print(f"{s.plan_gates['alice']:>9} | {tool}: {output}")

call("write_file", path="calc.py", content="x = 1")
call("submit_plan", plan="Create calc.py")
call("write_file", path="calc.py", content="x = 1")

print(s.run_review_plan(s.plan_request_ids["alice"], approve=True))
alice.handle_inbox(s.BUS.read_inbox("alice"))
call("write_file", path="calc.py", content="x = 1")
E
```

</details>

### Exercise 5. Worktrees

**Goal:** see that the task decides the working directory (section 2.6).

**Step 1. Run**

```sh
./run_s13.sh 5 en
```

**Step 2. You will see**

```text
Worktree 'auth' created at .../.worktrees/auth for task task_c239f810
  [claim] auth -> in_progress (owner: bob)
Wrote 10 bytes to auth.py
In the root directory? False
In the worktree?       True                               ← bob writes as usual, the file is in the worktree
1. Error: Worktree 'auth' is bound to active task ...     ← task not finished, removal refused
  [complete] auth
2. Error: Worktree 'auth' has 1 uncommitted change(s) ... ← uncommitted file, removal refused
  [worktree] removed: auth; branch retained
3. Worktree 'auth' removed; branch 'wt/auth' retained     ← forced: auth.py is lost, the branch stays
```

**Step 3. Open the code:** [`assignment_cwd`](code.py#L434) (picks the directory from the task) and [`remove_worktree`](code.py#L568) (the conditions for refusing).

**Step 4. Change it and run again:** put a `#` in front of `print(s.create_worktree("auth", task.id))`. Now `In the root directory?` is `True`: without a worktree, all teammates write to the same place. All three removals report `is not registered with Git`, because there is nothing to remove.

**You are done when** you can answer: how does a worktree help when two teammates both edit `auth.py`?

<details>
<summary>Code for this exercise</summary>

<!-- practice:5 -->
```sh
.venv/bin/python - <<'E'
import subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, "tests")
from test_agent_teams_runtime import load_lesson

repo = Path(tempfile.mkdtemp())
def git(*args):
    return subprocess.run(["git", "-c", "user.name=demo", "-c", "user.email=demo@example.com",
                           *args], cwd=repo, check=True, capture_output=True, text=True).stdout
git("init"); git("commit", "--allow-empty", "-m", "init")
s = load_lesson(repo)

task = s.create_task("auth")
print(s.create_worktree("auth", task.id))
s.claim_task(task.id, "bob")
bob = s.TeammateRuntime("bob", "dev", "Work", task.id, False)
print(bob.write("auth.py", "ok = True\n"))
print("In the root directory?", (repo / "auth.py").exists())
print("In the worktree?      ", (repo / ".worktrees/auth/auth.py").exists())

print("1.", s.remove_worktree("auth"))
s.complete_task(task.id, "bob")
s.release_completed_assignment("bob")
print("2.", s.remove_worktree("auth"))
print("3.", s.remove_worktree("auth", discard_changes=True))
print(git("branch"))
E
```

</details>

### Exercise 6. A whole team with a real model

Three small labs and then the full demo, all with Claude Haiku 5.5.

The three labs run through [lab_runner.py](lab_runner.py). It wraps `code.py` without changing it, and also:

- **Creates the tasks for you**, with short descriptions and a reminder to call [`complete_task`](code.py#L311), so you can focus on how the team works together.
- **Counts requests** and stops at the lab's budget, in case the model loops forever.
- **Retries** when the model is overloaded.

| Lab | Requests in test runs with Haiku 5.5 | Stops at |
|---|---|---|
| 6a | 11 | 18 |
| 6b | 15 | 24 |
| 6c | 14, or 16 if you reject the plan once | 20 |

**Warning:** the agents run real shell commands on your computer. Only some dangerous commands are blocked for teammates. Everything else runs without asking. The script uses a separate directory and stops `pip` from installing into the system Python, because in one test run an agent installed `pytest` on its own.

#### Before any lab

1. **Check that `.env`** has your key, see [Model setup](#model-setup).
2. **Open two terminals side by side**, both in the root of the repo.
   - Terminal 1 runs the lab and takes your prompts.
   - Terminal 2 shows the task board. Start the lab in terminal 1 **first**, then type `./run_s13.sh watch` in terminal 2. Press Ctrl+C to leave it.
3. **Copy the prompts from terminal 1.** The script prints them with the right task IDs for that run, so do not copy them from this guide. Each prompt must stay on **one line**. Paste it and press Enter.
4. **Know when to type the next prompt:** teammates work in the background, so log lines keep appearing after `s13 >>`. Wait until the log has been **quiet for a few seconds**.

#### How to read the log

The log has three kinds of lines. For example:

```text
  [model] alice: 1.4s, wants to use complete_task
[hook] complete_task(['task_2822faf0'])
      => alice asks to mark its task as done.
  [complete] Write hello.py
      => The task file now says completed. The runtime trusts this status, not what the agent says.
```

| Line | Comes from | Meaning |
|---|---|---|
| `[claim]`, `[bus]`, `[wake: ...]`... | `code.py` | The lesson's own events. Search for the same word in `code.py` to find the code behind it |
| `=> ...` | `demo_log.py` | Explains the event right above it in plain English |
| `[model] ...` | `demo_log.py` | One model call: which agent, how long it took, and what the model wants to do next |

When you type `q`, the `Summary` shows how many times each agent called the model, the total tokens, and the status of each task. To see the original log without explanations, go into a demo directory and run `code.py` directly.

#### Lab 6a. One teammate

**Goal:** follow one full life cycle with a real model (sections 2.1, 2.2 and 2.4).

**Step 1.** Terminal 1:

```sh
./run_s13.sh 6a
```

Wait for `s13 >>`. In terminal 2, run `./run_s13.sh watch`. The task `Write hello.py` is `pending`.

**Step 2.** Paste prompt 1 (`I want one teammate named alice...`). Lead makes a proposal and then **stops and waits for you**. Check that there is no `[teammate] alice spawned` line yet.

**Step 3.** Paste prompt 2 (`Go ahead...`), then **type nothing** and watch the log. The main lines, in order:

```text
[claim] Write hello.py -> in_progress (owner: alice)
[teammate] alice spawned as ...
[complete] Write hello.py
[bus] alice -> lead: (result) ...
[bus] alice -> lead: (idle_notification) ...
[wake: 2 team event(s) -> new turn]
```

Terminal 2 changes to `in_progress` and then `completed`.

**Step 4.** Paste prompt 3 (`Shut down alice.`). You will see `(shutdown_request)`, `(shutdown_response)`, `[teammate] alice finished`, `[protocol] ... -> approved`, and finally `[all teammates shut down]`.

**Step 5.** Type `q`. In the `Summary`, the task must be `completed (alice)`.

**Step 6.** Look at the file alice wrote. This command opens the newest demo directory:

```sh
cd "$(ls -d ~/s13-demos/*/ | tail -1)" && ls && cat hello.py
```

Then type `cd -` to go back to the repo.

**Question:** in step 3 you typed nothing after prompt 2. So who started Lead's next turn?

**Answer:** the runtime. [`wait_for_cli_event`](code.py#L1850) saw mail in Lead's inbox and returned `"wake"`, and the main loop ran a new Lead turn. The `[wake: ...]` line marks that moment.

#### Lab 6b. Two teammates in parallel

**Goal:** see parallel work, and a teammate taking a task by itself (sections 2.2 and 2.5).

**Step 1.** Terminal 1:

```sh
./run_s13.sh 6b
```

In terminal 2, run `./run_s13.sh watch`. Three tasks are already `pending`: `calc.py`, `convert.py`, and `USAGE.md`, which must wait for the other two.

**Step 2.** Paste prompt 1, the only prompt in this lab. Then type nothing and wait about 20 seconds.

**Step 3.** Find these in the log, in order:

1. Two `[claim]` lines, one for alice and one for bob.
2. `[model] alice` and `[model] bob` lines **mixed together**: both are working at the same time.
3. `[unblocked] Write USAGE.md`: both files are done.
4. `[idle] alice claimed ...: Write USAGE.md` (or bob): nobody assigned it, but someone took it.
5. `[complete] Write USAGE.md`.

**Step 4.** When terminal 2 shows all three tasks as `completed`, type `q` in terminal 1. The `Summary` shows who did which task.

**Question:** if you run it again, will the same teammate take `USAGE.md`? Why?

**Answer:** not necessarily. Each idle teammate checks the board every 2 seconds, counting from the moment it became idle. Whoever checks first after the task opens gets it, so it depends on how fast the model answered in that run. The lock makes sure only one of them gets it.

#### Lab 6c. Plan approval

**Goal:** see the plan gate with a real model (section 2.7).

**Step 1.** Terminal 1:

```sh
./run_s13.sh 6c
```

**Step 2.** Paste prompt 1 (`I confirm one teammate...`). Wait for `(plan_approval_request)` and `[wake: ...]`, and then for Lead to show you the plan.

**Step 3.** **Do not approve yet.** In terminal 2, check that the file does not exist:

```sh
ls "$(ls -d ~/s13-demos/*/ | tail -1)"
```

There is only `README.md` and no `greet.py`. The gate is closed.

**Step 4.** Paste prompt 2 (`Approve the plan...`). Only now do you see `(plan_approval_response) Plan approved.`, then `write_file` and `[complete]`.

**Step 5.** Run the `ls` command from step 3 again. Now `greet.py` is there. Type `q` in terminal 1.

**Step 6. Run it again and reject the plan.** Run `./run_s13.sh 6c` once more. In step 4, paste this line instead of prompt 2:

```text
Reject the plan with review_plan. Feedback: add a docstring. Then end your turn. When the new plan arrives, show it to me and wait for my decision.
```

Alice submits a new plan that includes a docstring. Now paste prompt 2 to approve it.

#### The full demo

**Goal:** watch Lead create the tasks and split the work from an ordinary request. Each run costs about $0.02-0.03 with Haiku 5.5. There is **no** request counter and no automatic stop here, so remember to type `q` when you are done.

**Step 1.** Terminal 1:

```sh
./run_s13.sh
```

**Step 2.** Paste prompt 1. Lead may react in two ways, and both are normal:

- **It stops and asks you:** type `Go ahead.`
- **It starts right away:** prompt 1 already asks for a team of two, so Lead may treat that as your agreement. In that case, skip `Go ahead.`

**Step 3.** Wait one or two minutes and look for: three `[create]` lines, an `[update]` line (the last task must wait for the first two), two `[teammate] ... spawned` lines, `[unblocked]`, and `[idle] ... claimed`. Lead chooses the teammates' names.

**Step 4.** If you have not seen `[all teammates shut down]`, type `Shut down all teammates.` Sometimes Lead shuts the team down by itself when the work is finished.

**Step 5.** Type `q`, then run the tests that the agents wrote:

```sh
cd "$(ls -d ~/s13-demos/*/ | tail -1)" && ls && python3 -m unittest
```

If it says `Ran 0 tests`, find the test file names in the `ls` output and run `python3 -m unittest <file name>`. Type `cd -` to go back to the repo.

#### Troubleshooting

| What you see | Cause and fix |
|---|---|
| Error `401` | The key is wrong or was deleted. Check `ANTHROPIC_API_KEY` |
| `Your credit balance is too low` | You are out of credit. Add more on the [Billing page](https://platform.claude.com/spending/billing) |
| Error `404` | `ANTHROPIC_BASE_URL` or `MODEL_ID` is wrong. Compare with [Model setup](#model-setup) |
| `[idle] ... resuming` repeats for the same task | The model forgot [`complete_task`](code.py#L311). Type `q` |
| `this lab used all of its ... requests` | The lab reached its budget. Type `q` and run it again |
| `RateLimitError, retrying in 5s` | The model is overloaded. The script retries by itself |
| Lead does not call the right tool | Enter the same prompt again |

The repeated `resuming` line is also a good lesson: the runtime trusts the **task status**, not what the model says.

**To try another model** in 6a, 6b or 6c, set [`MODEL`](code.py#L53). You do not need to edit `.env`. For example, Sonnet 5.6 costs 20 times as much per token as Haiku:

```sh
MODEL=claude-sonnet-5-6 ./run_s13.sh 6a
```

### Exercise 7. Read the tests

**Goal:** use the tests to understand the difficult cases.

**Step 1. Run** one test. The log it prints comes from that exact case:

```sh
./run_s13.sh 7 en
```

**Step 2. You will see** `OK` and these lines:

```text
[bus] alice -> lead: (result) Work is not complete yet.
[bus] alice -> lead: (idle_notification) Waiting for more work.
[idle] alice resuming task_b1e20ba7: Finish the report    ← no complete_task, so it is sent back to work
```

This is the case where the model ends its turn without finishing the task.

**Step 3. Open the test:** in `tests/test_agent_teams_runtime.py`, find [`test_idle_teammate_resumes_owned_task`](../tests/test_agent_teams_runtime.py#L1564). Read the setup at the top and the `assert` lines at the end.

**Step 4. Run three more tests.** Each one matches a section you have read:

| Test name | What it is about |
|---|---|
| [`test_idle_claim_is_atomic_across_teammates`](../tests/test_agent_teams_runtime.py#L1495) | Two idle teammates want the same task (2.5) |
| [`test_plan_approval_cannot_cross_assignment_boundary`](../tests/test_agent_teams_runtime.py#L1827) | An old plan does not open the gate for other work (2.7) |
| [`test_shutdown_response_must_come_from_requested_teammate`](../tests/test_agent_teams_runtime.py#L1000) | Only the right teammate can answer a shutdown request (2.7) |

Put the test name at the end of this command:

```sh
.venv/bin/python -m unittest tests.test_agent_teams_runtime -k test_idle_claim_is_atomic_across_teammates
```

<details>
<summary>The command the script runs</summary>

<!-- practice:7 -->
```sh
.venv/bin/python -m unittest tests.test_agent_teams_runtime -k test_idle_teammate_resumes_owned_task
```

</details>

---

## Part 4. Common problems

**Lead tries to create a second teammate but gets `Blocked by` or `cannot claim`.**
[`spawn_teammate`](code.py#L1442) fails if the task is blocked. By the time the task opens, an idle teammate has often taken it before Lead can create someone new. This is how the design is meant to work. To see two teammates in parallel, you need at least two independent tasks, as in lab 6b.

**Lead tells a teammate to stop, but it keeps working on the task.**
An ordinary message does not take a task away. The teammate still owns it, so when it is IDLE it continues the unfinished work. To really stop it, use [`request_shutdown`](code.py#L1465). The unfinished task then goes back to the board.

**Pasting a prompt with several lines goes wrong.**
Each line counts as a separate request, and the later lines get stuck until the next time you press Enter. Keep each prompt on one line.

**A teammate takes a task from an earlier run.**
`.tasks/` stays on disk after you quit. Use a new demo directory for each run.

**A worktree cannot be created.**
The current directory must be the root of a git repo with at least one commit.

**A teammate disappears in the middle of its work.**
If an API call fails (no credit, too many requests), the teammate stops. Look for a `[bus] ... (error)` line.

---

## Part 5. Check yourself

Answer first, then open the answer.

<details>
<summary>1. What is the core difference between a teammate and a subagent?</summary>

A teammate does not exit when its work is done. It keeps its `messages` and waits for new work in IDLE until it is shut down.
</details>

<details>
<summary>2. Why are <code>result</code> and <code>idle_notification</code> separate?</summary>

They answer two different questions: "what did you do" and "are you free". A single "done" does not make both clear.
</details>

<details>
<summary>3. <code>scan_unclaimed_tasks</code> already filters the tasks. Why does <code>claim_task</code> check again?</summary>

Someone else may take the task between listing and claiming. Only a check inside the lock, right before writing, can be trusted.
</details>

<details>
<summary>4. Alice is IDLE. A <code>shutdown_request</code> and a new task appear at the same time. What happens?</summary>

The IDLE loop always looks at the inbox first. If the shutdown request is already there, alice shuts down and leaves the new task for someone else.
</details>

<details>
<summary>5. How do "wait for the user to confirm" and "wait for plan approval" differ in certainty?</summary>

The first is an instruction in the prompt, and the model can get it wrong. The second is enforced by code: the tool is blocked even if the model calls it.
</details>

<details>
<summary>6. Does a worktree make it safe to run untrusted code?</summary>

No. It only separates the directory and the git branch. Shell commands can still reach the rest of the computer.
</details>

### Further exercises

1. Add a `broadcast` tool so Lead can send one message to every teammate.
2. Let a teammate retry a few times when the API fails, instead of stopping at once.
3. Add a `priority` field to Task and make [`claim_next_task`](code.py#L1145) prefer more important tasks.

**Next:** [s14 - MCP](../s14_mcp_plugin/README.md), connecting tools from outside services.
