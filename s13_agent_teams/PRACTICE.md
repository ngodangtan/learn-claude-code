# s13 Practice: What Each Command Does

A short overview of every `./run_s13.sh` command: what the script does, what you do, and what you learn. The most useful part is [Each command, step by step](#each-command-step-by-step): who types what, and what happens next. It also explains [how to verify the result](#how-to-verify-the-result) and [how the script works](#how-the-script-works). For the step-by-step instructions, see [Part 3 of the study guide](GUIDE.md#part-3-practice).

There are two groups:

| Group | Commands | Model | Cost |
|---|---|---|---|
| [Offline exercises](#offline-exercises) | `1` to `5`, and `7` | None, or a fake one | Free |
| [Labs with a real model](#labs-with-a-real-model) | `6a`, `6b`, `6c`, and the full demo | Claude Haiku 5.5 | A little credit |

## Each command, step by step

**The script never types a prompt for you.** In the labs it only *prints* the prompts. You copy one, paste it after `s13 >>`, and press Enter. In the offline exercises there is nothing to type at all. See [Where do the prompts come from?](#where-do-the-prompts-come-from)

**You can copy the prompts below exactly as they are.** They name each task by its title, such as "Write hello.py", and Lead looks up the ID with `list_tasks`. The prompts on your screen say the same thing with the ID already filled in, such as `task_f5fc6589`. Both work, so use whichever you like.

The labs use these real tasks:

| Lab | Task title | What the teammate must do | Waits for |
|---|---|---|---|
| `6a` | Write hello.py | Create `hello.py` that prints `Hello from alice` | Nothing |
| `6b` | Write calc.py | Create `calc.py` with `add(a, b)` and `subtract(a, b)` | Nothing |
| `6b` | Write convert.py | Create `convert.py` with `km_to_miles(km)` | Nothing |
| `6b` | Write USAGE.md | Read both files, then write one example for each function | Write calc.py, Write convert.py |
| `6c` | Write greet.py | Create `greet.py` with `greet(name)` | Nothing |

### `./run_s13.sh 6a`: one teammate

**Before you type anything**, the script creates one task on the board, "Write hello.py", with status `pending`. It prints three prompts and shows `s13 >>`. No agent is working yet, and no model has been called.

**Prompt 1. You paste:**

```text
I want one teammate named alice to do the task "Write hello.py", which is already on the board. Propose this in two sentences and wait for my confirmation.
```

| Who | What happens | Log line |
|---|---|---|
| Lead | Finds the task on the board | `[hook] list_tasks(...)` |
| Lead | Answers with a short proposal and stops | `[hook] Stop` |

Nothing has been created yet. alice does not exist. Lead is waiting for you.

**Prompt 2. You paste:**

```text
Go ahead. Call spawn_teammate once with name alice and the ID of the task "Write hello.py", then end your turn. When team events arrive, reply with one short sentence and call no tools.
```

| Who | What happens | Log line |
|---|---|---|
| Lead | Creates alice. The task now belongs to her | `[claim]`, `[teammate] alice spawned` |
| Lead | Ends its turn, so `s13 >>` comes back | `[hook] Stop` |
| alice | Writes the file, in the background | `[hook] write_file(...)` |
| alice | Marks the task as done | `[complete] Write hello.py` |
| alice | Tells Lead the result, and that she is free | `[bus] ... (result)`, `[bus] ... (idle_notification)` |
| Runtime | Sees mail for Lead and starts a Lead turn. **You typed nothing** | `[wake: 2 team event(s) -> new turn]` |
| Lead | Tells you that alice has finished | a sentence from Lead |

alice is still alive, but idle.

**Prompt 3. You paste:**

```text
Shut down alice.
```

| Who | What happens | Log line |
|---|---|---|
| Lead | Asks alice to stop | `[bus] lead -> alice: (shutdown_request)` |
| alice | Agrees, and her thread ends | `(shutdown_response)`, `[teammate] alice finished` |
| Runtime | Matches the answer to the request | `[protocol] ... -> approved` |
| Lead | Tells you the team is finished | `[all teammates shut down]` |

**Finally, you type** `q`. The script prints the `Summary` and exits. `hello.py` is in the demo directory.

### `./run_s13.sh 6b`: two teammates in parallel

**Before you type anything**, the script creates three tasks: "Write calc.py", "Write convert.py", and "Write USAGE.md". The last one is blocked until the first two are done.

**Prompt 1, the only one. You paste:**

```text
I confirm a team of two. First call list_tasks to get the task IDs. Then, in one response, call spawn_teammate twice: alice with the task "Write calc.py", and bob with the task "Write convert.py". Then end your turn. Do not assign "Write USAGE.md": an idle teammate will claim it. When team events arrive, reply with one short sentence and call no tools.
```

| Who | What happens | Log line |
|---|---|---|
| Lead | Looks up the task IDs | `[hook] list_tasks(...)` |
| Lead | Creates alice for calc.py and bob for convert.py | two `[claim]`, two `[teammate] ... spawned` |
| alice and bob | Write their files **at the same time** | their `[model]` and `[hook]` lines are mixed |
| Whoever finishes second | Completes the last blocker, so USAGE.md opens | `[unblocked] Write USAGE.md` |
| alice or bob | Is idle, sees USAGE.md and takes it. Nobody assigned it | `[idle] alice claimed ...` |
| The same teammate | Reads both files, writes USAGE.md, completes the task | `[complete] Write USAGE.md` |
| Lead | Is woken each time mail arrives, and reports to you | `[wake: ...]` |

You type nothing after prompt 1. When all three tasks are `completed`, **type** `q`.

### `./run_s13.sh 6c`: you approve a plan

**Before you type anything**, the script creates one task, "Write greet.py".

**Prompt 1. You paste:**

```text
I confirm one teammate. First call list_tasks to get the task ID. Then call spawn_teammate once with name alice, the task "Write greet.py" and require_plan true. Then end your turn. When the plan arrives, show it to me and wait for my decision.
```

| Who | What happens | Log line |
|---|---|---|
| Lead | Looks up the task ID | `[hook] list_tasks(...)` |
| Lead | Creates alice with the rule "plan first" | `[teammate] alice spawned` |
| alice | Writes a plan and sends it. She cannot write files yet | `[bus] ... (plan_approval_request)` |
| Runtime | Wakes Lead | `[wake: ...]` |
| Lead | Shows you the plan and waits | the plan, in Lead's words |

`greet.py` does not exist yet. The decision is yours.

**Prompt 2. You paste:**

```text
Approve the plan with review_plan, then end your turn. When team events arrive, reply with one short sentence and call no tools.
```

| Who | What happens | Log line |
|---|---|---|
| Lead | Sends your approval to alice | `[bus] ... (plan_approval_response) Plan approved.` |
| alice | May write now, so she creates `greet.py` | `[hook] write_file(...)` |
| alice | Completes the task and reports | `[complete]`, `[bus] ... (result)` |
| Lead | Is woken and tells you it is done | `[wake: ...]` |

**Finally, you type** `q`.

### `./run_s13.sh`: the full demo

**Before you type anything**, the task board is empty. Lead must create the tasks itself.

**Prompt 1. You paste:**

```text
Create two independent Python modules, calc.py and convert.py, each with its own unittest file. Use a team of two, one module each. Add a final task for USAGE.md that depends on both. Do not install packages.
```

| Who | What happens | Log line |
|---|---|---|
| Lead | Creates three tasks and makes the last one wait for the others | three `[create]`, one `[update]` |
| Lead | Either asks for your agreement, or creates the team right away | a question, or `[teammate] ... spawned` |

**Prompt 2.** Type `Go ahead.` only if Lead asked and is waiting. After that, the work goes on as in 6b, with names that Lead chooses.

**Prompt 3.** Type `Shut down all teammates.` if you have not seen `[all teammates shut down]`. Then type `q`.

### `./run_s13.sh 3 en` and the other offline exercises

You type only the command. The program does everything in a fixed order and exits after a few seconds.

| Exercise | What the program does, in order |
|---|---|
| `3` | 1. Creates the task `config` and starts alice on it. 2. She completes it and becomes idle. 3. The program adds the task `docs` without assigning it. 4. alice takes it and completes it. 5. The program asks her to shut down, and she stops |
| `1` | 1. Creates `config` and `tests`, where `tests` waits for `config`. 2. alice and bob both try to take `config`. 3. One gets it, the other is refused. 4. The winner completes it, and `tests` becomes ready |
| `2` | 1. Sends two messages to Lead. 2. Prints the mailbox file. 3. Reads the messages, which deletes the file. 4. Lets alice sleep until a message arrives half a second later |
| `4` | 1. alice tries to write a file and is blocked. 2. She submits a plan. 3. She tries again and is still blocked. 4. The program approves the plan. 5. She tries again and the file is written |
| `5` | 1. Creates a git repo and a worktree for bob's task. 2. bob writes a file, which lands in the worktree. 3. The program tries to remove the worktree: refused, because the task is not done. 4. It completes the task and tries again: refused, because a file is not committed. 5. It forces the removal, which works |
| `7` | Runs one test and prints `OK` |

## How to verify the result

Check the summary, the files, the code, and the log. The summary alone is not proof: `completed` only means that an agent said the task was done.

### 1. Read the summary

It is printed after you type `q`. Every task should be `completed`. For example, in 6b:

```text
Task: Write calc.py - completed (alice)
Task: Write convert.py - completed (bob)
```

### 2. Look at the files

Go to the newest demo directory:

```bash
cd "$(ls -d ~/s13-demos/*/ | tail -1)"
ls
cat .tasks/*.json     # status, owner and dependencies of each task
```

If there is no `.tasks` directory, no task was created in that run.

### 3. Run the code

Run these inside the demo directory:

| Command | How to check | Expected result |
|---|---|---|
| `6a` | `python3 hello.py` | `Hello from alice` |
| `6b` | `python3 -c "from calc import *; print(add(2,3), subtract(5,2))"` | `5 3` |
| `6b` | `python3 -c "from convert import *; print(km_to_miles(10))"` | About `6.21` |
| `6b` | `cat USAGE.md` | One example for each function |
| `6c` | `python3 -c "from greet import *; print(greet('Sam'))"` | A greeting. The text can vary, and an extra `None` is fine |
| Full demo | `python3 -m unittest -v` | `OK` |

If the full demo says `Ran 0 tests`, the names of the test files probably do not start with `test`. Run `ls`, then give the name directly, such as `python3 -m unittest calc_test`.

### 4. Check the team behavior in the log

This is the real point of the lesson:

- **6a:** `[wake: ...]` appears although you typed nothing, and `[all teammates shut down]` appears at the end.
- **6b:** `[idle] ... claimed ...: Write USAGE.md` appears after `[unblocked]`.
- **6c:** `greet.py` is written only after `Plan approved.`

### Verify the offline exercises

They run in a temporary directory, so no files are left to check. Compare the output with [the steps of each exercise](#run_s13sh-3-en-and-the-other-offline-exercises). Exercise 7 should print `OK`.

## How the script works

`run_s13.sh` contains no lesson code. It prepares the environment and then starts the right Python program. The first word after `./run_s13.sh` decides which path it takes:

```text
./run_s13.sh <word>
      │
      ├─ 1-5, 7 ───► take the code block from the guide ───► run it with a fake or no model
      ├─ 6a 6b 6c ─► new demo directory ───► lab_runner.py ─► code.py + real model
      ├─ (nothing) ► new demo directory ───► demo_log.py ───► code.py + real model
      └─ watch ────► print the task files of the latest demo every second
```

Every path except `watch` first checks that `.venv` exists and has the libraries. If not, the script creates it and installs them. This is why the first run is slower.

### Path 1: offline exercises

Example: `./run_s13.sh 3 en`

1. The [`run_practice`](../run_s13.sh#L33) function opens `GUIDE.md`, because you typed `en`. Without `en` it opens `README.vi.md`.
2. It finds the hidden marker `<!-- practice:3 -->` and copies the code block right after it. The code you read in the guide is the code that runs, so if you edit the block, the next run uses your change.
3. It runs that block. For exercises 1 to 5, the block is a small Python program.
4. The Python program calls [`load_lesson`](../tests/test_agent_teams_runtime.py#L41). This loads `code.py` in a new temporary directory and replaces the Anthropic library with a fake one, so nothing is sent over the internet.
5. `code.py` is loaded as a module, so its functions are ready but its chat loop does not start. You see no `s13 >>` prompt.
6. The program calls the lesson functions in a fixed order, such as [`create_task`](code.py#L133) and then [`spawn_teammate_thread`](code.py#L1398). The log lines come from the real `code.py`. Only exercise 3 needs a model, and it uses a fake one.
7. The program ends by itself.

Exercise 7 is a little different: its block runs one test from the `tests/` directory.

### Path 2: labs 6a, 6b and 6c

Example: `./run_s13.sh 6a`

1. The [`enter_demo_dir`](../run_s13.sh#L49) function checks that `.env` has a key. It then creates a directory such as `~/s13-demos/20261229-110019`, makes it a git repo with one commit, and moves into it. The agents work there, not in this repo.
2. The script starts `lab_runner.py`, which reads your key and `MODEL_ID` from `.env`.
3. [`demo_log.install`](demo_log.py#L138) turns on the `=>` explanations and the `[model]` lines.
4. [`install_meter`](lab_runner.py#L103) wraps every model call. It counts requests, stops at the lab's budget, and retries when the model is overloaded.
5. [`seed_tasks`](lab_runner.py#L124) creates the lab's tasks as files in `.tasks/`, using the lesson's own functions.
6. It prints the prompts with the real task IDs filled in.
7. It runs `code.py` as a normal program. The `s13 >>` prompt appears, and from here on you are talking to Lead.
8. When you type `q`, the chat loop ends and the `Summary` is printed. The program then exits, and any teammate thread that is still running stops with it.

### Path 3: the full demo

`./run_s13.sh` also creates a new demo directory, but it starts `demo_log.py` instead of `lab_runner.py`. You still get the explanations and the summary. There are no ready-made tasks and no request limit: Lead plans the work itself, and you decide when to stop.

### Where do the prompts come from?

The prompts are fixed text, written in advance. No AI makes them up when you run the script, and the script does not send them. Lead receives a prompt only after you paste it and press Enter.

| Command | Where the prompts are written |
|---|---|
| `6a`, `6b`, `6c` | [`LABS`](lab_runner.py#L32) in `lab_runner.py` |
| The full demo | [`run_demo`](../run_s13.sh#L78) in `run_s13.sh` |

For the labs, the script changes one thing: it fills in the task IDs of this run.

```text
In the file:     ...alice to do {hello}, which is already on the board...
On your screen:  ...alice to do task_f790f53b, which is already on the board...
```

The IDs are different in every run, so never reuse an ID from an earlier run. Copy the prompt from your screen, or use the prompts [on this page](#each-command-step-by-step), which use task titles instead of IDs.

**You can also write your own prompt**, in any language. For example:

```text
Which tasks are on the board now?
```

The ready-made prompts keep the lab on its planned path and use few requests. With your own prompts, Lead may act differently from the tables above. In labs 6a, 6b and 6c, every extra question also counts toward the request limit.

### What happens after you paste a prompt

This part is the same in the labs and in the full demo:

```text
you paste a prompt
  → code.py adds it to Lead's history and calls the model
  → the model answers with a tool call, such as spawn_teammate
  → code.py runs the tool: alice claims the task, and her thread starts
  → Lead's turn ends and "s13 >>" comes back, while alice works in the background
  → alice's thread calls the model again and again, and runs its tool calls
  → alice finishes and puts a message in Lead's mailbox
  → code.py sees the mail and starts a new Lead turn: [wake: ...]
```

This is why log lines keep appearing after `s13 >>` even though you typed nothing.

### Which file does what?

| File | Job |
|---|---|
| [run_s13.sh](../run_s13.sh) | Prepares everything and picks the path |
| [code.py](code.py) | The lesson itself: Lead, teammates, tasks and mailboxes. Never changed by the script |
| [lab_runner.py](lab_runner.py) | Extra help for the labs: tasks, prompts, request limit |
| [demo_log.py](demo_log.py) | Explanations in the log, and the summary |
| [GUIDE.md](GUIDE.md), [README.vi.md](README.vi.md) | Hold the code of the offline exercises |

## Offline exercises

The script takes the code of the exercise from [GUIDE.md](GUIDE.md) and runs it. Exercises 1 to 5 call the functions in [code.py](code.py) directly, inside a temporary directory. You only run the command and read the output.

`en` selects the English version. Without it, the script runs the same exercise from [README.vi.md](README.vi.md) with Vietnamese output.

| Command | What the script does | What you learn | Main code |
|---|---|---|---|
| `./run_s13.sh 3 en` | Starts alice with a fake model that follows a fixed script. She does the task `config`, becomes idle, takes the task `docs` by herself, and is then asked to stop | The life of a teammate: WORK → IDLE → WORK → shutdown | [`TeammateRuntime.run`](code.py#L1362) |
| `./run_s13.sh 1 en` | Lets alice and bob try to take the task `config` at the same moment. The task `tests` must wait for `config` | A lock makes sure only one agent gets a task | [`claim_task`](code.py#L281) |
| `./run_s13.sh 2 en` | Sends Lead two messages, prints the mailbox file, reads the messages, then lets alice sleep until new mail arrives | A mailbox is just a file. Reading it deletes it, and new mail wakes the reader at once | [`MessageBus.send`](code.py#L876), [`MessageBus.wait_for_messages`](code.py#L898) |
| `./run_s13.sh 4 en` | Alice tries to write a file three times: with no plan, while her plan is waiting, and after it is approved | The code really blocks the first two tries. Only the third one writes the file | [`_run_teammate_tool`](code.py#L1038) |
| `./run_s13.sh 5 en` | Creates a separate directory (a worktree) for bob's task, lets bob write a file there, then tries to remove the directory three times | The task decides the working directory, and uncommitted code is not deleted by accident | [`assignment_cwd`](code.py#L434), [`remove_worktree`](code.py#L568) |
| `./run_s13.sh 7 en` | Runs one existing test, where a teammate stops before its task is finished | The runtime sends the teammate back to work | [`TeammateRuntime.wait_for_work`](code.py#L1328) |

## Labs with a real model

The script creates a new directory in `~/s13-demos/` and prints the prompts. **You paste the prompts one at a time.** Wait until the log is quiet before you paste the next one, and type `q` to quit.

These commands need your API key in `.env`, see [Model setup](GUIDE.md#model-setup).

| Command | What happens |
|---|---|
| `./run_s13.sh 6a` | Lead proposes, you agree, alice writes `hello.py`, and then you ask Lead to shut her down |
| `./run_s13.sh 6b` | Alice writes `calc.py` while bob writes `convert.py`. When both are done, an idle teammate takes `USAGE.md` by itself |
| `./run_s13.sh 6c` | Alice submits a plan. She can write `greet.py` only after you approve it |
| `./run_s13.sh` | The full demo: Lead creates the tasks, forms the team and splits the work |

`./run_s13.sh watch` is not an exercise. Open it in a second terminal to see the task status of the latest demo.

## Why start with exercise 3?

Exercise 3 shows the whole story in about 5 seconds. The other exercises look closely at one part each:

- Exercise 1: how a task is taken.
- Exercise 2: how messages are sent.
- Exercise 4: how a teammate asks for permission.

In labs 6a, 6b and 6c you see the same mechanisms again, this time with a real model.

When you run exercise 3, look for this line:

```text
[idle] alice claimed task_...: docs
```

Nobody gave `docs` to alice. She took it by herself while she was idle. This is the biggest difference between a teammate and a subagent.

**Suggested order:** `3`, `1`, `2`, `4`, `6a`, `6b`, `6c`, the full demo, then `5` and `7`.
