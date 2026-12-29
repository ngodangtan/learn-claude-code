# s13: Agent Teams — Đội agent và các giao thức phối hợp

Tài liệu tiếng Việt, viết dựa trên [README.md](README.md) và [code.py](code.py). Đây là bản giải thích kèm thực hành, không phải bản dịch từng câu. Bản tiếng Anh: [GUIDE.md](GUIDE.md).

**Mục lục**

- [Chạy nhanh](#chạy-nhanh)
- [Phần 1. Hiểu bài toán](#phần-1-hiểu-bài-toán)
- [Phần 2. Giải thích từng cơ chế](#phần-2-giải-thích-từng-cơ-chế)
  - [Nên đọc hàm nào trong code.py](#28-lộ-trình-đọc-code)
- [Phần 3. Thực hành](#phần-3-thực-hành)
- [Phần 4. Lỗi hay gặp](#phần-4-lỗi-hay-gặp)
- [Phần 5. Tự kiểm tra](#phần-5-tự-kiểm-tra)

---

## Chạy nhanh

Không cần học hay chạy bài 1–12 trước.

### Cấu hình model

Tài liệu này dùng **Claude Haiku 5.5**, gọi thẳng API của Anthropic. Tạo file `.env` ở thư mục gốc của repo với ba dòng:

```text
ANTHROPIC_API_KEY=key-anthropic-cua-ban
ANTHROPIC_BASE_URL=https://api.anthropic.com
MODEL_ID=claude-haiku-5-5
```

| Dòng | Ý nghĩa | Dễ sai |
|---|---|---|
| `ANTHROPIC_API_KEY` | Key tạo trong [Claude Console](https://platform.claude.com/), bắt đầu bằng `sk-ant-` | Không có dấu cách quanh dấu `=` |
| `ANTHROPIC_BASE_URL` | Địa chỉ API của Anthropic | Không thêm `/v1/messages`, thư viện tự thêm |
| `MODEL_ID` | [ID của model](https://platform.claude.com/docs/en/models/haiku-5-5/overview) | Viết `5-5`, không phải `5.5` |

Bạn không cần tự viết lệnh `curl` hay các header `x-api-key`, `anthropic-version`: thư viện `anthropic` trong `code.py` lo việc đó.

Haiku 5.5 là model **trả phí**: $0.10 mỗi triệu token vào, $0.50 mỗi triệu token ra (tháng 12/2026). Khi chạy thử, cả ba bài 6a, 6b, 6c tốn khoảng $0.012, demo đầy đủ khoảng $0.02–0.03 mỗi lần. Xem số đã dùng ở [trang Cost](https://platform.claude.com/spending/cost).

File `.env` đã nằm trong `.gitignore`. Đừng commit hay gửi key cho người khác.

### Chạy

Từ thư mục gốc của repo:

```sh
./run_s13.sh
```

Lệnh này mở demo đầy đủ. Script [run_s13.sh](../run_s13.sh) tự cài `.venv` nếu chưa có, tạo một thư mục demo mới trong `~/s13-demos/`, và in sẵn các prompt để chép.

| Lệnh | Tác dụng | Gọi model |
|---|---|---|
| `./run_s13.sh 1` đến `5`, và `7` | Bài offline ở [Phần 3](#phần-3-thực-hành) | Không |
| `./run_s13.sh` | Demo đầy đủ: Lead tự tạo task và chia việc | Có |
| `./run_s13.sh 6a` | Một teammate: đề xuất, xác nhận, làm việc, shutdown | Có |
| `./run_s13.sh 6b` | Hai teammate song song, người rảnh tự nhận việc | Có |
| `./run_s13.sh 6c` | Bạn duyệt plan trước khi teammate được ghi file | Có |
| `./run_s13.sh watch` | Xem bảng việc của lần demo mới nhất | Không |

**Bắt đầu từ đâu?** Chạy `./run_s13.sh 3`, rồi làm theo [danh sách từng bước ở Phần 3](#làm-theo-thứ-tự-nào).

Các thư mục trong `~/s13-demos/` không tự xóa, hãy dọn khi không cần nữa.

---

## Phần 1. Hiểu bài toán

### Vì sao cần nhiều agent?

Giả sử bạn nhờ một agent refactor cả backend: phần cấu hình, phần đăng nhập và phần test. Một agent vẫn làm được, nhưng phải làm lần lượt. Càng về sau, những chi tiết đầu tiên càng trôi khỏi context của nó.

Chia việc cho nhiều agent thì nhanh hơn, nhưng sinh ra các câu hỏi mới:

| Câu hỏi | Cơ chế trả lời | Mục |
|---|---|---|
| Ai quyết định chia việc? | Lead đề xuất, người dùng xác nhận | 2.1 |
| Agent phụ có nhớ việc cũ không? | Teammate sống lâu, có `messages` riêng | 2.2 |
| Các agent nói chuyện thế nào? | [`MessageBus`](code.py#L852): mỗi agent một file inbox | 2.3 |
| Lead biết có kết quả bằng cách nào? | Runtime đánh thức Lead | 2.4 |
| Hai agent cùng muốn một task thì sao? | Claim trong lock | 2.5 |
| Hai agent sửa cùng một chỗ thì sao? | Worktree (tùy chọn) | 2.6 |
| Làm sao bắt agent xin phép trước khi sửa? | Cổng duyệt plan và `request_id` | 2.7 |

### Bức tranh tổng thể

```text
        Bạn
         │  yêu cầu, xác nhận
         ▼
   ┌───────────┐   spawn_teammate(task_id)    ┌──────────────────┐
   │   Lead    │ ───────────────────────────► │ Teammate (thread)│
   │           │ ◄─────────────────────────── │   WORK ⇄ IDLE    │
   └─────┬─────┘   result, idle_notification  └────────┬─────────┘
         │              qua .mailboxes/                │
         │                                             │ claim / complete
         └──────────────►  .tasks/  ◄──────────────────┘
                       (bảng việc chung)
```

Sơ đồ gốc của khóa học: [tổng quan](images/agent-teams-overview.en.svg), [giao thức](images/team-protocols-overview.en.svg).

### Các khái niệm cần nhớ

- **Lead**: agent nói chuyện với bạn, chia việc và điều phối.
- **Teammate**: agent phụ, chạy vòng lặp riêng trong một thread riêng.
- **WORK** và **IDLE**: hai trạng thái của teammate. WORK là đang làm việc, IDLE là đang rảnh và chờ việc, xem [IDLE là gì](#idle-là-gì).
- **Runtime** (hay harness): phần code Python bao quanh model. Nó chạy tool, chuyển tin nhắn, giữ lock. Model không tự làm những việc này.
- **Task**: một file JSON trong `.tasks/`, gồm:
  - `status`: `pending` → `in_progress` → `completed`
  - `owner`: ai đang giữ task
  - `blockedBy`: những task phải xong trước
  - `worktree`: thư mục làm việc riêng, nếu có

> **Ý quan trọng nhất của bài:** teammate không phải một loại agent mới. Nó vẫn là vòng lặp "gọi model → chạy tool → gọi model". Điểm khác là khi hết việc nó **không thoát**, mà chuyển sang chờ.

---

## Phần 2. Giải thích từng cơ chế

Tên trong ngoặc là hàm hoặc class trong `code.py`. Phần này chỉ để đọc hiểu, các bước chạy nằm ở [Phần 3](#phần-3-thực-hành).

### 2.1. Lead đề xuất, bạn xác nhận

Tạo thêm agent làm tăng chi phí và thêm người có quyền sửa file. Vì vậy system prompt của Lead ([`PROMPT_SECTIONS["teams"]`](code.py#L629)) yêu cầu nó đề xuất team trước và chờ bạn đồng ý rồi mới gọi [`spawn_teammate`](code.py#L1442).

Đây là **quy định trong prompt**, không phải chốt chặn trong code. Model thường tuân theo nhưng không có gì bảo đảm tuyệt đối. Hãy so sánh với cổng duyệt plan ở mục 2.7, là thứ được code cưỡng chế.

### 2.2. Vòng đời của teammate

| | Subagent (s06) | Teammate (s13) |
|---|---|---|
| Vòng đời | Một lần rồi hết | `WORK → IDLE → WORK` đến khi shutdown |
| Context | Chỉ cho một việc | Giữ qua nhiều việc |
| Giao tiếp | Trả về một kết quả | Nhận và gửi tin nhiều lần |

Vòng lặp chính ([`TeammateRuntime.run`](code.py#L1362)), rút gọn:

```python
state = "continue"
while state != "stop":
    if state == "idle" and not self.wait_for_work():
        break
    state = self.work()
```

**Pha WORK** ([`work`](code.py#L1277)) xử lý inbox, gọi model một lượt, rồi trả về một trong ba trạng thái:

| Trả về | Khi nào |
|---|---|
| `"continue"` | Model gọi tool. Chạy tool xong thì lặp tiếp |
| `"idle"` | Model không gọi tool nữa, coi như xong lượt việc |
| `"stop"` | Nhận yêu cầu shutdown hợp lệ, hoặc gọi API bị lỗi |

**Pha IDLE** ([`wait_for_work`](code.py#L1328)) tìm việc theo đúng thứ tự:

1. **Inbox** có tin thì xử lý trước.
2. **Task của mình còn dở** thì làm tiếp ([`resumable_task`](code.py#L1139)).
3. **Task sẵn sàng trên bảng việc** thì tự claim ([`claim_next_task`](code.py#L1145)).
4. Không có gì thì lặp lại. Mỗi vòng chờ tin tối đa 2 giây ([`IDLE_SCAN_INTERVAL`](code.py#L1122)).

Inbox đứng đầu vì lệnh shutdown, kết quả duyệt plan và chỉ đạo của Lead phải có tác dụng trước khi teammate nhận thêm việc. Task còn dở đứng trước task mới để không có task nào bị bỏ rơi giữa chừng.

Khi teammate kết thúc mà task chưa xong, [`release_teammate_assignment`](code.py#L473) trả task về `pending` để người khác nhận.

#### IDLE là gì?

*Idle* nghĩa là "rảnh, đang chờ". Teammate ở trạng thái IDLE đã xong việc hiện tại nhưng **vẫn còn sống**, sẵn sàng làm tiếp.

Hãy hình dung một nhân viên vừa làm xong việc. Người đó không nghỉ việc, chỉ ngồi tại bàn, để ý hộp thư và bảng việc chung. Có thư hoặc có việc mới là làm ngay.

| | WORK | IDLE | Đã shutdown |
|---|---|---|---|
| Thread | Đang chạy | Vẫn chạy, chủ yếu là ngủ chờ | Đã kết thúc |
| Gọi model | Có, tốn token | **Không, không tốn token** | Không |
| Nhớ việc cũ (`messages`) | Có | Có | Mất |
| Nhận việc mới | Khi xong lượt hiện tại | Có | Không, phải tạo teammate mới |

**Khi nào vào IDLE?** Khi model trả lời mà không gọi tool nào nữa. Lúc đó [`work`](code.py#L1277) trả về `"idle"` và teammate gửi `idle_notification` cho Lead.

**Khi nào rời IDLE?** Một trong ba trường hợp:

- Có tin trong inbox, ví dụ Lead giao thêm việc: quay lại WORK.
- Có task để làm, là task của mình còn dở hoặc task mới tự nhận được: quay lại WORK.
- Nhận `shutdown_request` hợp lệ: kết thúc hẳn.

Trong log, lúc alice vào rồi rời IDLE trông như sau:

```text
[bus] alice -> lead: (idle_notification) Waiting for more work.    ← vào IDLE
[idle] alice claimed task_b07f5180: Write USAGE.md                 ← tự nhận việc, quay lại WORK
```

Ba điều dễ nhầm:

- **IDLE không có nghĩa là task đã xong.** Model có thể ngừng gọi tool mà quên [`complete_task`](code.py#L311). Khi đó runtime bắt nó làm tiếp, log in ra `[idle] ... resuming`.
- **IDLE không phải shutdown.** Teammate chờ mãi cho đến khi có việc, bị yêu cầu dừng, hoặc bạn thoát chương trình.
- **Chờ duyệt plan không hẳn là IDLE.** Teammate cũng ngồi chờ trong [`wait_for_work`](code.py#L1328), nhưng trạng thái là `waiting_approval`. Nó chỉ đọc inbox, không tự nhận task mới.

### 2.3. MessageBus: hộp thư của từng agent

Lead và teammate không dùng chung `messages`, nếu không kết quả tool của người này sẽ lẫn vào suy luận của người kia. Thay vào đó, mỗi agent có một file `.mailboxes/<tên>.jsonl`, mỗi dòng là một tin:

```json
{"from": "alice", "to": "lead", "content": "Xong", "type": "result", "metadata": {}}
```

| Hàm | Việc làm |
|---|---|
| [`send`](code.py#L876) | Thêm một dòng vào inbox người nhận, rồi báo cho ai đang chờ |
| [`peek`](code.py#L893) | Xem có tin không, không lấy ra |
| [`read_inbox`](code.py#L889) | Đọc hết tin rồi **xóa file** |
| [`wait_for_messages`](code.py#L898) | Ngủ đến khi có tin hoặc hết giờ |

Đọc xong là xóa, nên mỗi inbox chỉ nên có một nơi đọc. Với Lead, nơi đó là [`consume_lead_inbox`](code.py#L970).

### 2.4. Runtime đánh thức Lead

Lead **không có** tool kiểu `check_inbox`. Nếu có, model sẽ phải hỏi đi hỏi lại "có tin chưa?", vừa tốn token vừa tốn thời gian. Thay vào đó, [`wait_for_cli_event`](code.py#L1850) cùng lúc theo dõi bàn phím của bạn và inbox của Lead:

```text
teammate gửi tin
  → wait_for_cli_event thấy inbox có tin
  → consume_lead_inbox lấy tin, cập nhật trạng thái giao thức
  → format_team_events ghép thành "[Team events] ..."
  → thêm vào history và chạy một lượt Lead mới
```

Trên màn hình bạn sẽ thấy `[wake: 2 team event(s) -> new turn]`.

Thường là 2 event vì mỗi lần xong lượt việc, teammate gửi hai tin khác nghĩa:

- `result`: "Tôi làm được gì?"
- `idle_notification`: "Tôi đang rảnh, nhận thêm việc được."

### 2.5. Claim task: thấy chưa chắc đã được nhận

Tìm và nhận là hai bước tách biệt:

- [`scan_unclaimed_tasks`](code.py#L1125) chỉ **liệt kê** task `pending`, chưa có chủ và không bị chặn. Danh sách này có thể cũ ngay sau khi đọc.
- [`claim_task`](code.py#L281) mới là bước **quyết định**. Nó kiểm tra lại mọi điều kiện rồi ghi chủ mới, tất cả trong [`task_store_lock`](code.py#L71).

Nếu không có lock, chuyện này có thể xảy ra:

```text
alice đọc: task đang pending
                              bob đọc: task đang pending
alice ghi: owner = alice
                              bob ghi: owner = bob     ← ghi đè, cả hai cùng làm
```

[`task_store_lock`](code.py#L71) gồm hai lớp: `RLock` cho các thread trong cùng chương trình, và khóa file (`fcntl.flock`) cho các chương trình khác nhau dùng chung `.tasks/`.

Mỗi teammate chỉ được giữ một task tại một thời điểm, và chỉ chủ của task mới gọi [`complete_task`](code.py#L311) được.

### 2.6. Worktree: thư mục riêng cho một task

Khi hai teammate có thể sửa cùng file, Lead gọi [`create_worktree(name, task_id)`](code.py#L489). Runtime tạo thư mục `.worktrees/<name>` trên nhánh `wt/<name>` và gắn nó vào task.

Khi teammate claim task đó, [`teammate_assignments`](code.py#L66) ghi lại thư mục làm việc. Từ đó `bash`, `read_file`, `write_file`, `edit_file` và `glob` của teammate chạy trong thư mục này. Teammate không cần biết gì về worktree. Chưa claim task nào thì các tool này báo lỗi.

Ba điều cần nhớ:

- **Không phải sandbox.** Lệnh shell vẫn chạm được tới mọi nơi mà chương trình có quyền.
- **Không tự commit, không tự merge.** Code nằm lại ở worktree cho đến khi bạn xử lý.
- **Model không xóa được worktree.** [`remove_worktree`](code.py#L568) chỉ dành cho code của host, và từ chối nếu còn thay đổi chưa commit.

### 2.7. Giao thức có `request_id`

Tin nhắn tự do đủ cho trao đổi thường ngày. Nhưng với "cho phép" và "tắt máy", đoán ý từ câu chữ là quá rủi ro. Hai việc này dùng tin có kiểu và mã yêu cầu, lưu trong [`pending_requests`](code.py#L934).

**Shutdown** (Lead hỏi, teammate trả lời):

```text
Lead      ── shutdown_request  (req_123) ──►  teammate
Lead      ◄── shutdown_response (req_123) ──  teammate, rồi thread kết thúc
```

**Duyệt plan** (teammate hỏi, Lead trả lời):

```text
teammate  ── plan_approval_request  (req_456, plan) ──►  Lead
teammate  ◄── plan_approval_response (req_456, duyệt?) ──  Lead
```

[`match_response`](code.py#L944) chỉ chấp nhận trả lời khi đúng mã, đúng loại, đúng người gửi và yêu cầu còn `pending`. Nhờ vậy một câu trả lời lạc hoặc lặp lại không làm đổi trạng thái.

**Cổng duyệt plan** nằm ở [`_run_teammate_tool`](code.py#L1038):

| Trạng thái | Đọc file | `bash`, `write_file`, `edit_file` |
|---|---|---|
| `not_required` | Được | Được |
| `required`, `pending`, `rejected` | Được | **Bị chặn** |
| `approved` | Được | Được |

Đây là chốt chặn thật: dù model có cố gọi `write_file`, code vẫn không chạy. Sự chấp thuận cũng gắn với đúng task đó, teammate đổi task thì phải xin lại.

### 2.8. Lộ trình đọc code

`code.py` dài khoảng 1.900 dòng, nhưng phần lõi của bài 13 chỉ nằm trong khoảng 20 hàm. Đọc theo bốn chặng dưới đây, đừng đọc từ trên xuống. Số dòng có thể lệch nếu `code.py` được cập nhật, khi đó hãy tìm theo tên hàm. Bấm vào tên hàm hoặc biến để mở đúng dòng trong `code.py`.

**Cách đọc mỗi chặng:** đọc các hàm theo số thứ tự, chú ý điều ghi ở cột cuối. Cuối chặng có một câu hỏi, hãy thử tự trả lời trước khi đọc đáp án ngay bên dưới.

#### Chặng 1. Teammate sống như thế nào

Đây là chặng quan trọng nhất.

| # | Hàm | Làm gì | Chú ý khi đọc |
|---|---|---|---|
| 1 | [`agent_loop`](code.py#L1796) | Vòng lặp của Lead | Giống các bài trước: gọi model, chạy tool, lặp đến khi model không gọi tool nữa. Đọc để so sánh với [`work`](code.py#L1277) |
| 2 | [`spawn_teammate_thread`](code.py#L1398) | Tạo teammate | Claim task **trước**, mở thread **sau**. Claim thất bại thì không có teammate nào được tạo |
| 3 | [`TeammateRuntime.run`](code.py#L1362) | Vòng đời WORK/IDLE | Chỉ có một vòng `while` ngắn. Xem cả khối `finally`: teammate chết vì lý do gì thì task dở cũng được trả lại |
| 4 | [`TeammateRuntime.work`](code.py#L1277) | Pha WORK, **một** lượt model | Dòng đầu tiên đọc inbox. Tìm ba chỗ `return`: `"continue"`, `"idle"`, `"stop"` |
| 5 | [`TeammateRuntime.wait_for_work`](code.py#L1328) | Pha IDLE | Thứ tự các khối `if` chính là thứ tự ưu tiên: inbox, task còn dở, task mới |

Khác biệt cốt lõi nằm giữa hàm 1 và hàm 4. [`agent_loop`](code.py#L1796) chạy một mạch đến hết việc. [`work`](code.py#L1277) chỉ chạy một lượt rồi trả quyền về cho [`run`](code.py#L1362), nên teammate đọc được inbox **giữa hai lần gọi model**. Nhờ vậy nó nhận được lệnh shutdown khi đang làm dở.

**Câu hỏi:** nếu xóa [`wait_for_work`](code.py#L1328) và cho [`run`](code.py#L1362) thoát khi gặp `"idle"`, teammate sẽ giống khái niệm nào ở bài s06?

**Trả lời:** giống **subagent**, tức là làm một việc rồi biến mất. Cụ thể sẽ mất ba thứ:

- **Trí nhớ:** `messages` mất theo thread. Việc sau phải tạo teammate mới và giải thích lại từ đầu.
- **Tự nhận việc:** không còn ai ngồi chờ, nên task vừa hết bị chặn phải đợi Lead giao.
- **Nhận tin sau khi xong việc:** Lead nhờ sửa thêm thì [`run_send_message`](code.py#L1458) chỉ báo `Teammate 'alice' is not active`.

Vậy [`wait_for_work`](code.py#L1328) chính là phần biến một subagent thành teammate.

#### Chặng 2. Chia việc không giẫm chân nhau

| # | Hàm | Làm gì | Chú ý khi đọc |
|---|---|---|---|
| 6 | [`claim_task`](code.py#L281) | Nhận task | Mọi lệnh kiểm tra và lệnh [`save_task`](code.py#L205) đều nằm trong **cùng một** khối [`with task_store_lock()`](code.py#L71). Đó là lý do hai người không thể cùng nhận một task |
| 7 | [`claim_next_task`](code.py#L1145) | Người rảnh tự tìm việc | Vòng `for` thử từng task. Task vừa thấy có thể đã bị người khác lấy, khi đó thử task kế tiếp |
| 8 | [`complete_task`](code.py#L311) | Hoàn thành task | Kiểm tra đúng chủ, kiểm tra plan đã duyệt, rồi tìm các task vừa hết bị chặn để in `[unblocked]` |

Phần cốt lõi của [`claim_task`](code.py#L281), rút gọn:

```python
with task_store_lock():                 # từ đây chỉ một người được vào
    task = load_task(task_id)           # đọc lại, không tin dữ liệu cũ
    if task.status != "pending":
        return "... cannot claim"       # người khác đã nhận
    if not can_start(task_id):
        return "Blocked by: ..."        # còn task phải xong trước
    task.owner = owner
    task.status = "in_progress"
    save_task(task)                     # ghi xong mới nhả lock
```

**Câu hỏi:** [`scan_unclaimed_tasks`](code.py#L1125) đã lọc task `pending` rồi, vì sao [`claim_task`](code.py#L281) vẫn kiểm tra lại?

**Trả lời:** vì danh sách có thể đã cũ. Giữa lúc liệt kê và lúc nhận có một khoảng hở:

```text
alice: scan_unclaimed_tasks  → thấy task X đang pending
bob:   scan_unclaimed_tasks  → cũng thấy task X đang pending
alice: claim_task(X)         → "Claimed ..."
bob:   claim_task(X)         → "Task X is in_progress, cannot claim"
```

[`claim_task`](code.py#L281) đọc lại file khi **đang giữ lock**, nên bob thấy trạng thái mới nhất và bị từ chối. Nếu bỏ bước kiểm tra lại, bob sẽ ghi đè lên alice và cả hai cùng làm một việc. Bob không bị lỗi gì, vòng `for` trong [`claim_next_task`](code.py#L1145) chỉ thử task kế tiếp.

#### Chặng 3. Tin nhắn và đánh thức Lead

| # | Hàm | Làm gì | Chú ý khi đọc |
|---|---|---|---|
| 9 | [`MessageBus.send`](code.py#L876) | Gửi tin | Ghi thêm một dòng JSON vào file, rồi `notify_all()` để đánh thức người đang chờ |
| 10 | [`MessageBus.wait_for_messages`](code.py#L898) | Chờ tin | `_changed.wait(...)` là ngủ thật, không tốn CPU và không gọi model |
| 11 | [`wait_for_cli_event`](code.py#L1850) | Chờ bạn gõ phím **hoặc** có tin cho Lead | Trả về `"user"`, `"wake"` hoặc `"quit"` |
| 12 | [`__main__`](code.py#L1868) | Vòng lặp chính của chương trình | Nhánh `"user"` và nhánh `"wake"` khác nguồn, nhưng cuối cùng đều thêm vào `history` rồi gọi [`agent_loop`](code.py#L1796) |

**Câu hỏi:** Lead không có tool `check_inbox`. Vậy dòng nào đưa kết quả của alice vào `history` của Lead?

**Trả lời:** trong [`__main__`](code.py#L1868), nhánh `"wake"`:

```python
inbox = consume_lead_inbox()
history.append({
    "role": "user",
    "content": format_team_events(inbox),
})
```

Kết quả của alice được thêm vào với `"role": "user"`, giống như một tin nhắn bạn vừa gõ. Chỉ khác là nó bắt đầu bằng `[Team events]`. Với model, đây là một lượt hội thoại bình thường. Việc theo dõi hộp thư do runtime làm, model không phải hỏi.

#### Chặng 4. Xin phép và tắt máy

Chặng khó nhất, nên để cuối.

| # | Hàm | Làm gì | Chú ý khi đọc |
|---|---|---|---|
| 13 | [`_run_teammate_tool`](code.py#L1038) | Chạy tool cho teammate | Cổng duyệt plan nằm ngay đầu hàm, **trước** khi tool chạy. Bị chặn thì trả về chuỗi `Blocked: ...` cho model đọc |
| 14 | [`match_response`](code.py#L944) | Ghép câu trả lời với yêu cầu | Bốn lệnh `if` liên tiếp: có mã này không, đúng loại không, đúng người không, còn `pending` không |

Sau đó lần theo hai luồng. Mỗi bảng là một chuỗi hàm gọi nối nhau, đọc từ trên xuống.

**Duyệt plan**

| Bước | Ai chạy | Hàm | Làm gì |
|---|---|---|---|
| 1 | Teammate | [`_teammate_submit_plan`](code.py#L1011) | Tạo `request_id`, đóng cổng (`pending`) |
| 2 | Lead | [`run_review_plan`](code.py#L1492) | Ghi `approved` hoặc `rejected`, gửi trả lời |
| 3 | Teammate | [`apply_plan_response`](code.py#L1060) | Kiểm tra đúng mã, mở cổng nếu được duyệt |

**Tắt máy**

| Bước | Ai chạy | Hàm | Làm gì |
|---|---|---|---|
| 1 | Lead | [`run_request_shutdown`](code.py#L1465) | Tạo `request_id`, gửi yêu cầu |
| 2 | Teammate | [`apply_shutdown_request`](code.py#L1091) | Kiểm tra yêu cầu có thật không |
| 3 | Teammate | [`TeammateRuntime.handle_inbox`](code.py#L1248) | Gửi `shutdown_response`, trả về `True` để dừng |
| 4 | Lead | [`match_response`](code.py#L944) | Đánh dấu yêu cầu là `approved` |

**Câu hỏi:** Lead duyệt plan của task A, nhưng lúc đó alice đã chuyển sang task B. [`run_review_plan`](code.py#L1492) phát hiện bằng điều kiện nào?

**Trả lời:** bằng điều kiện này:

```python
if (state.work_version != work_version or state.task_id != task_id):
    return f"Request {request_id} belongs to an earlier assignment"
```

Khi alice nộp plan, yêu cầu ghi lại hai thứ: `task_id` là task đang giữ, và `work_version` là số tăng thêm mỗi lần alice nhận hoặc trả task. Lúc duyệt, hai giá trị này được so với hiện tại. Khác một trong hai là từ chối.

Trên thực tế, alice khó chuyển từ A sang B khi đang chờ duyệt: [`complete_task`](code.py#L311) bị cổng chặn, còn [`wait_for_work`](code.py#L1328) không tự nhận task mới. Tình huống dễ gặp hơn là alice nộp plan khi **chưa giữ task nào**, rồi mới gọi [`claim_task`](code.py#L281). Lúc đó [`advance_assignment_version`](code.py#L92) tăng `work_version` và đưa cổng về lại `required`. Lead duyệt plan cũ sẽ bị từ chối, và alice phải nộp plan mới cho task vừa nhận.

Điều kiện này là lớp bảo vệ cuối, để một sự chấp thuận cũ không mở cổng cho việc khác.

#### Bốn biến cần biết

Các hàm trên dùng chung vài biến toàn cục. Gặp chúng thì tra ở đây:

| Biến | Chứa gì |
|---|---|
| [`active_teammates`](code.py#L915) | Tên teammate → `working`, `waiting_approval`, `idle` hoặc `stopping` |
| [`teammate_assignments`](code.py#L66) | Tên teammate → task đang giữ và thư mục làm việc |
| [`plan_gates`](code.py#L916) | Tên teammate → trạng thái cổng duyệt plan |
| [`pending_requests`](code.py#L934) | `request_id` → yêu cầu shutdown hoặc duyệt plan |

#### Chưa cần đọc

- **Tool cơ bản** ([`run_bash`](code.py#L672), [`run_read`](code.py#L693), [`run_write`](code.py#L704)...), **hook** và **kiểm tra quyền**: đã học ở các bài trước.
- **Khai báo tool** ([`TOOLS`](code.py#L1658), [`TEAMMATE_TOOLS`](code.py#L1589)): chỉ là mô tả JSON, lướt qua để biết Lead và teammate có tool gì.
- **Worktree** ([`create_worktree`](code.py#L489), [`remove_worktree`](code.py#L568)): phần nâng cao. Đọc sau khi xong bốn chặng.

---

## Phần 3. Thực hành

Bài 1 đến 5 và bài 7 chạy offline: không cần API key, không tốn tiền, dữ liệu nằm trong thư mục tạm. Bài 6 dùng Claude Haiku 5.5 nên cần `.env` và tốn một ít credit.

### Làm theo thứ tự nào?

Đọc xong Phần 2 rồi làm lần lượt danh sách này, xong bài nào thì đánh dấu bài đó. Trong ngoặc là chặng của [lộ trình đọc code](#28-lộ-trình-đọc-code) nên xem lại trước khi làm:

- [ ] `./run_s13.sh 3`: [vòng đời teammate](#bài-3-trọn-vòng-đời-một-teammate), quan trọng nhất nên làm đầu tiên (chặng 1)
- [ ] `./run_s13.sh 1`: [hai người giành một task](#bài-1-hai-người-giành-một-task) (chặng 2)
- [ ] `./run_s13.sh 2`: [hộp thư](#bài-2-mở-hộp-thư-ra-xem) (chặng 3)
- [ ] `./run_s13.sh 4`: [cổng duyệt plan](#bài-4-cổng-duyệt-plan) (chặng 4)
- [ ] `./run_s13.sh 6a`: [một teammate với model thật](#bài-6a-một-teammate)
- [ ] `./run_s13.sh 6b`: [hai teammate song song](#bài-6b-hai-teammate-song-song)
- [ ] `./run_s13.sh 6c`: [bạn duyệt plan](#bài-6c-duyệt-plan)
- [ ] `./run_s13.sh`: [demo đầy đủ](#demo-đầy-đủ)
- [ ] `./run_s13.sh 5` và `7`: [worktree](#bài-5-worktree) và [đọc test](#bài-7-đọc-test), phần nâng cao

### Mỗi bài offline làm thế nào?

1. **Mở terminal** và vào thư mục gốc của repo, nơi có file `run_s13.sh`. Gõ `ls run_s13.sh` để kiểm tra, thấy tên file là đúng chỗ.
2. **Chạy lệnh** của bài. Lần đầu script tự cài thư viện nên hơi lâu.
3. **So kết quả** với phần "Bạn sẽ thấy". Mã như `task_e24d7916` hay `req_357989` là ngẫu nhiên, của bạn sẽ khác.
4. **Mở hàm** được chỉ trong `code.py` và tìm đoạn sinh ra kết quả đó.
5. **Sửa rồi chạy lại.** Bấm mở "Code của bài", sửa thẳng trong file `README.vi.md` này, lưu lại, rồi chạy đúng lệnh cũ. Script đọc code từ chính file này. Xong thì hoàn tác (Cmd+Z) và lưu lại.

Các bài offline mượn hàm [`load_lesson`](../tests/test_agent_teams_runtime.py#L41) trong `tests/` để nạp `code.py` với thư viện Anthropic giả.

### Từ dòng log tìm về hàm

Khi chạy bất kỳ bài nào, thấy dòng nào thì mở hàm đó:

| Dòng log | Hàm in ra |
|---|---|
| `[teammate] ... spawned` | [`spawn_teammate_thread`](code.py#L1398) |
| `[claim]` | [`claim_task`](code.py#L281) |
| `[complete]`, `[unblocked]` | [`complete_task`](code.py#L311) |
| `[bus]` | [`MessageBus.send`](code.py#L876) |
| `[idle] ... claimed`, `[idle] ... resuming` | [`TeammateRuntime.wait_for_work`](code.py#L1328) |
| `[protocol]` | [`match_response`](code.py#L944) |
| `[wake: ...]` | [`__main__`](code.py#L1868) |
| `[teammate] ... finished` | [`TeammateRuntime.run`](code.py#L1362) |

### Bài 1. Hai người giành một task

**Mục tiêu:** thấy claim an toàn và `blockedBy` hoạt động (mục 2.5).

**Bước 1. Chạy**

```sh
./run_s13.sh 1
```

**Bước 2. Bạn sẽ thấy**

```text
Sẵn sàng: ['config']                                      ← tests còn bị chặn nên không có ở đây
  [claim] config -> in_progress (owner: alice)
alice -> Claimed task_e24d7916 (config)                   ← alice nhận được
bob -> Task task_e24d7916 is in_progress, cannot claim    ← bob đến sau, bị từ chối
  [complete] config
  [unblocked] tests                                       ← config xong, tests được mở
Completed task_e24d7916 (config)
Unblocked: tests
Sẵn sàng: ['tests']
```

Có lúc bob nhanh hơn alice. Điều không đổi là luôn chỉ **một** người nhận được.

**Bước 3. Mở code:** [`claim_task`](code.py#L281). Tìm dòng tạo ra chữ `cannot claim`, rồi kiểm tra nó nằm trong khối [`with task_store_lock()`](code.py#L71).

**Bước 4. Sửa và chạy lại:** cho người không phải chủ hoàn thành task. Thêm dòng này ngay **trước** dòng `print(s.complete_task(config.id, owner))`:

```python
print("carol ->", s.complete_task(config.id, "carol"))
```

Bạn sẽ thấy `carol -> Task ... is owned by alice, not carol; cannot complete`.

**Xong bài khi** bạn trả lời được: vì sao bob không ghi đè lên alice?

<details>
<summary>Code của bài</summary>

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
s.update_task(tests.id, [config.id])          # tests phải chờ config
print("Sẵn sàng:", [t.subject for t in s.scan_unclaimed_tasks()])

def grab(name):
    print(name, "->", s.claim_task(config.id, name))
threads = [threading.Thread(target=grab, args=(n,)) for n in ("alice", "bob")]
for t in threads: t.start()
for t in threads: t.join()

owner = s.load_task(config.id).owner
print(s.complete_task(config.id, owner))
print("Sẵn sàng:", [t.subject for t in s.scan_unclaimed_tasks()])
E
```

</details>

### Bài 2. Mở hộp thư ra xem

**Mục tiêu:** hiểu đọc là xóa, và chờ tin không cần hỏi liên tục (mục 2.3, 2.4).

**Bước 1. Chạy**

```sh
./run_s13.sh 2
```

**Bước 2. Bạn sẽ thấy**

```text
  [bus] alice -> lead: (result) Config done
  [bus] alice -> lead: (idle_notification) Waiting for more work.
File inbox:                                               ← chỉ là file text, mỗi dòng một JSON
{"from": "alice", "to": "lead", "content": "Config done", "type": "result", ...}
{"from": "alice", "to": "lead", "content": "Waiting for more work.", "type": "idle_notification", ...}

Lead sẽ thấy:                                             ← đoạn chữ thật sự gửi cho model
[Team events]
[result] alice: Config done
[idle_notification] alice: Waiting for more work.
Còn tin không? False                                      ← đọc xong là file bị xóa
  [bus] lead -> alice: (message) New work
alice thức dậy sau 0.5 giây, không phải 5                 ← có tin là dậy ngay
```

**Bước 3. Mở code:** [`MessageBus.send`](code.py#L876) và [`MessageBus.wait_for_messages`](code.py#L898). Tìm cặp `notify_all()` và `_changed.wait(...)`: một bên gọi dậy, một bên ngủ chờ.

**Bước 4. Sửa và chạy lại:** đổi `threading.Timer(0.5,` thành `threading.Timer(3,`. Dòng cuối sẽ thành `alice thức dậy sau 3.0 giây`. Alice dậy theo lúc tin đến, không theo lịch cố định.

**Xong bài khi** bạn trả lời được: vì sao mỗi inbox chỉ nên có một nơi đọc?

<details>
<summary>Code của bài</summary>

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
print("File inbox:\n" + (s.MAILBOX_DIR / "lead.jsonl").read_text())
print("Lead sẽ thấy:\n" + s.format_team_events(s.consume_lead_inbox()))
print("Còn tin không?", s.BUS.peek("lead"))

threading.Timer(0.5, s.BUS.send, ("lead", "alice", "New work")).start()
start = time.monotonic()
s.BUS.wait_for_messages("alice", timeout=5)
print(f"alice thức dậy sau {time.monotonic() - start:.1f} giây, không phải 5")
E
```

</details>

### Bài 3. Trọn vòng đời một teammate

**Mục tiêu:** thấy `WORK → IDLE → tự nhận việc → shutdown` (mục 2.2). Đây là bài quan trọng nhất.

**Bước 1. Chạy** (mất khoảng 5 giây)

```sh
./run_s13.sh 3
```

**Bước 2. Bạn sẽ thấy**

```text
  [claim] config -> in_progress (owner: alice)            ← WORK: nhận việc đầu tiên
  [teammate] alice spawned as dev
[hook] complete_task(['task_9b245b7b'])
  [complete] config
  [bus] alice -> lead: (result) Done.
  [bus] alice -> lead: (idle_notification) Waiting for more work.
--- alice: {'alice': 'idle'} | thêm task mới, ...         ← IDLE: rảnh nhưng chưa thoát
  [claim] docs -> in_progress (owner: alice)
  [idle] alice claimed task_2ce4a628: docs                ← tự nhận, không ai giao
[hook] complete_task(['task_2ce4a628'])
  [complete] docs
  [bus] alice -> lead: (result) Done.
  [bus] alice -> lead: (idle_notification) Waiting for more work.
--- yêu cầu shutdown
  [bus] lead -> alice: (shutdown_request) ...
  [bus] alice -> lead: (shutdown_response) ...            ← trả lời trước rồi mới dừng
  [teammate] alice finished
  [protocol] req_357989 -> approved
--- còn sống: {}                                          ← không còn ai
```

**Bước 3. Mở code:** đọc [`TeammateRuntime.run`](code.py#L1362), rồi [`TeammateRuntime.work`](code.py#L1277), rồi [`TeammateRuntime.wait_for_work`](code.py#L1328). Với mỗi dòng log ở trên, thử chỉ ra hàm nào in nó. Đáp án ở bảng [từ dòng log tìm về hàm](#từ-dòng-log-tìm-về-hàm).

**Bước 4. Sửa và chạy lại:** thêm dấu `#` trước dòng `s.create_task("docs")`. Đoán trước kết quả rồi mới chạy. Bạn sẽ thấy bốn dòng về `docs` và hai dòng `[bus]` theo sau biến mất: alice ngồi IDLE cho đến khi bị yêu cầu shutdown.

**Xong bài khi** bạn trả lời được: vì sao alice không thoát sau khi xong `config`?

<details>
<summary>Code của bài</summary>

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
    """Thấy task thì hoàn thành luôn, còn lại thì nói Done."""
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
print("--- alice:", s.active_teammates, "| thêm task mới, không giao cho ai")
s.create_task("docs")
time.sleep(3)
print("--- yêu cầu shutdown")
s.run_request_shutdown("alice")
time.sleep(1)
s.consume_lead_inbox()
print("--- còn sống:", s.active_teammates)
E
```

</details>

### Bài 4. Cổng duyệt plan

**Mục tiêu:** thấy code chặn thật, không chỉ nhắc trong prompt (mục 2.7).

**Bước 1. Chạy**

```sh
./run_s13.sh 4
```

**Bước 2. Bạn sẽ thấy** (cột bên trái là trạng thái cổng)

```text
 required | write_file: Blocked: plan status is required. ...   ← chưa nộp plan: chặn
  pending | submit_plan: Plan submitted (req_832651). ...
  pending | write_file: Blocked: plan status is pending. ...    ← đang chờ duyệt: vẫn chặn
Plan approved (req_832651)
 approved | write_file: Wrote 5 bytes to calc.py                ← đã duyệt: ghi được
```

Giữa các dòng này còn có `[hook]` và `[bus]`. Để ý: hai lần bị chặn **không** có dòng `[hook] write_file`, vì tool chưa hề chạy.

**Bước 3. Mở code:** [`_run_teammate_tool`](code.py#L1038). Tìm chữ `Blocked: plan status is`, và xem nó nằm trước dòng `handler(**block.input)`.

**Bước 4. Sửa và chạy lại:** đổi `approve=True` thành `approve=False`. Dòng cuối sẽ thành `rejected | write_file: Blocked: plan status is rejected`. Muốn ghi được file, teammate phải gọi [`submit_plan`](code.py#L1011) lần nữa và được duyệt.

**Xong bài khi** bạn trả lời được: nếu model lờ đi lời dặn và cứ gọi `write_file`, chuyện gì xảy ra?

<details>
<summary>Code của bài</summary>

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

### Bài 5. Worktree

**Mục tiêu:** thấy task quyết định thư mục làm việc (mục 2.6).

**Bước 1. Chạy**

```sh
./run_s13.sh 5
```

**Bước 2. Bạn sẽ thấy**

```text
Worktree 'auth' created at .../.worktrees/auth for task task_c239f810
  [claim] auth -> in_progress (owner: bob)
Wrote 10 bytes to auth.py
Ở thư mục gốc? False
Ở worktree?    True                                       ← bob ghi bình thường, file nằm ở worktree
1. Error: Worktree 'auth' is bound to active task ...     ← task chưa xong, không cho xóa
  [complete] auth
2. Error: Worktree 'auth' has 1 uncommitted change(s) ... ← còn file chưa commit, không cho xóa
  [worktree] removed: auth; branch retained
3. Worktree 'auth' removed; branch 'wt/auth' retained     ← ép xóa: mất auth.py, nhánh vẫn còn
```

**Bước 3. Mở code:** [`assignment_cwd`](code.py#L434) (chọn thư mục theo task) và [`remove_worktree`](code.py#L568) (các điều kiện từ chối xóa).

**Bước 4. Sửa và chạy lại:** thêm dấu `#` trước dòng `print(s.create_worktree("auth", task.id))`. Lần này `Ở thư mục gốc?` là `True`: không có worktree thì mọi teammate ghi chung một chỗ. Ba lần xóa đều báo `is not registered with Git`, vì không có gì để xóa.

**Xong bài khi** bạn trả lời được: hai teammate cùng sửa `auth.py` thì worktree giúp được gì?

<details>
<summary>Code của bài</summary>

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
print("Ở thư mục gốc?", (repo / "auth.py").exists())
print("Ở worktree?   ", (repo / ".worktrees/auth/auth.py").exists())

print("1.", s.remove_worktree("auth"))
s.complete_task(task.id, "bob")
s.release_completed_assignment("bob")
print("2.", s.remove_worktree("auth"))
print("3.", s.remove_worktree("auth", discard_changes=True))
print(git("branch"))
E
```

</details>

### Bài 6. Cả đội với model thật

Ba bài nhỏ rồi tới demo đầy đủ, chạy bằng Claude Haiku 5.5.

Ba bài nhỏ đi qua [lab_runner.py](lab_runner.py). File này bọc bên ngoài `code.py` (không sửa `code.py`) và làm thêm:

- **Tạo sẵn task** với mô tả ngắn, có câu nhắc gọi [`complete_task`](code.py#L311), để bạn tập trung vào phần phối hợp.
- **Đếm request** và tự dừng khi chạm ngân sách của bài, phòng khi model lặp vô hạn.
- **Thử lại** khi model quá tải.

| Bài | Số request khi chạy thử với Haiku 5.5 | Tự dừng ở |
|---|---|---|
| 6a | 11 | 18 |
| 6b | 15 | 24 |
| 6c | 14, hoặc 16 nếu từ chối plan một lần | 20 |

**Cảnh báo:** agent chạy lệnh shell thật trên máy bạn. Teammate chỉ bị chặn một số lệnh nguy hiểm, các lệnh khác chạy mà không hỏi. Script dùng thư mục riêng và chặn `pip` cài vào Python hệ thống, vì khi chạy thử có lần agent đã tự cài `pytest`.

#### Chuẩn bị cho mọi bài 6

1. **Kiểm tra `.env`** đã có key, xem [Cấu hình model](#cấu-hình-model).
2. **Mở hai terminal cạnh nhau**, cả hai đều vào thư mục gốc của repo.
   - Terminal 1 để chạy bài và nhập prompt.
   - Terminal 2 để xem bảng việc. Chạy bài ở terminal 1 **trước**, rồi mới gõ ở terminal 2: `./run_s13.sh watch`. Thoát bằng Ctrl+C.
3. **Chép prompt từ terminal 1.** Script in sẵn các prompt có đúng mã task của lần chạy đó, nên đừng chép từ tài liệu này. Mỗi prompt phải nằm trên **một dòng**. Dán xong bấm Enter.
4. **Biết khi nào nhập tiếp:** teammate chạy nền nên log vẫn hiện ra sau dấu `s13 >>`. Đợi log **đứng yên vài giây** rồi hãy nhập prompt sau.

#### Cách đọc log

Log gồm ba loại dòng. Ví dụ:

```text
  [model] alice: 1.4s, wants to use complete_task
[hook] complete_task(['task_2822faf0'])
      => alice asks to mark its task as done.
  [complete] Write hello.py
      => The task file now says completed. The runtime trusts this status, not what the agent says.
```

| Dòng | Nguồn | Ý nghĩa |
|---|---|---|
| `[claim]`, `[bus]`, `[wake: ...]`... | `code.py` | Sự kiện gốc của bài học. Tìm đúng chữ này trong `code.py` để thấy đoạn code sinh ra nó |
| `=> ...` | `demo_log.py` | Giải thích sự kiện ngay phía trên bằng tiếng Anh đơn giản |
| `[model] ...` | `demo_log.py` | Một lần gọi model: của ai, mất bao lâu, model muốn làm gì tiếp |

Khi bạn nhập `q`, phần `Summary` cho biết mỗi agent gọi model bao nhiêu lần, tổng số token, và trạng thái từng task. Muốn xem log gốc, không có giải thích, thì vào một thư mục demo rồi chạy thẳng `code.py`.

#### Bài 6a. Một teammate

**Mục tiêu:** đi hết một vòng đời với model thật (mục 2.1, 2.2, 2.4).

**Bước 1.** Terminal 1:

```sh
./run_s13.sh 6a
```

Đợi đến khi thấy `s13 >>`. Terminal 2: `./run_s13.sh watch`, sẽ thấy task `Write hello.py` đang `pending`.

**Bước 2.** Dán prompt 1 (`I want one teammate named alice...`). Lead đề xuất rồi **dừng lại chờ bạn**. Kiểm tra: chưa có dòng `[teammate] alice spawned`.

**Bước 3.** Dán prompt 2 (`Go ahead...`), rồi **không gõ gì nữa** và nhìn log chạy. Các dòng chính, theo thứ tự:

```text
[claim] Write hello.py -> in_progress (owner: alice)
[teammate] alice spawned as ...
[complete] Write hello.py
[bus] alice -> lead: (result) ...
[bus] alice -> lead: (idle_notification) ...
[wake: 2 team event(s) -> new turn]
```

Terminal 2 lúc này chuyển sang `in_progress` rồi `completed`.

**Bước 4.** Dán prompt 3 (`Shut down alice.`). Bạn sẽ thấy `(shutdown_request)`, `(shutdown_response)`, `[teammate] alice finished`, `[protocol] ... -> approved`, và cuối cùng là `[all teammates shut down]`.

**Bước 5.** Gõ `q`. Phần `Summary` hiện ra, task phải là `completed (alice)`.

**Bước 6.** Xem file alice vừa viết. Lệnh này mở thư mục demo mới nhất:

```sh
cd "$(ls -d ~/s13-demos/*/ | tail -1)" && ls && cat hello.py
```

Xem xong gõ `cd -` để quay lại repo.

**Tự hỏi:** ở bước 3 bạn không nhập gì sau prompt 2, vậy ai khởi động lượt mới của Lead?

**Trả lời:** runtime. [`wait_for_cli_event`](code.py#L1850) thấy inbox của Lead có tin nên trả về `"wake"`, và vòng lặp chính chạy một lượt Lead mới. Dòng `[wake: ...]` chính là lúc đó.

#### Bài 6b. Hai teammate song song

**Mục tiêu:** thấy việc chạy song song và tự nhận việc (mục 2.2, 2.5).

**Bước 1.** Terminal 1:

```sh
./run_s13.sh 6b
```

Terminal 2: `./run_s13.sh watch`. Có sẵn ba task `pending`: `calc.py`, `convert.py`, và `USAGE.md` phải chờ hai task kia.

**Bước 2.** Dán prompt 1, prompt duy nhất của bài này. Sau đó không gõ gì và chờ khoảng 20 giây.

**Bước 3.** Tìm trong log, theo thứ tự:

1. Hai dòng `[claim]`, một của alice và một của bob.
2. Các dòng `[model] alice` và `[model] bob` **xen kẽ nhau**: hai người đang làm cùng lúc.
3. `[unblocked] Write USAGE.md`: cả hai file đã xong.
4. `[idle] alice claimed ...: Write USAGE.md` (hoặc bob): không ai giao mà vẫn có người nhận.
5. `[complete] Write USAGE.md`.

**Bước 4.** Khi terminal 2 hiện cả ba task `completed`, gõ `q` ở terminal 1. `Summary` cho biết ai làm task nào.

**Tự hỏi:** chạy lại lần nữa, người nhận `USAGE.md` có giống lần trước không? Vì sao?

**Trả lời:** không chắc. Mỗi teammate rảnh sẽ dò bảng việc sau mỗi 2 giây, tính từ lúc người đó bắt đầu rảnh. Ai dò trúng trước sau khi task được mở thì nhận được, nên phụ thuộc vào tốc độ model của lần chạy đó. Lock bảo đảm chỉ một người nhận.

#### Bài 6c. Duyệt plan

**Mục tiêu:** thấy cổng duyệt plan với model thật (mục 2.7).

**Bước 1.** Terminal 1:

```sh
./run_s13.sh 6c
```

**Bước 2.** Dán prompt 1 (`I confirm one teammate...`). Chờ đến khi có `(plan_approval_request)`, `[wake: ...]`, rồi Lead viết plan ra cho bạn đọc.

**Bước 3.** **Khoan duyệt.** Ở terminal 2, kiểm tra file chưa được tạo:

```sh
ls "$(ls -d ~/s13-demos/*/ | tail -1)"
```

Chỉ có `README.md`, chưa có `greet.py`. Cổng đang đóng.

**Bước 4.** Dán prompt 2 (`Approve the plan...`). Lúc này mới có `(plan_approval_response) Plan approved.`, rồi `write_file` và `[complete]`.

**Bước 5.** Chạy lại lệnh `ls` ở bước 3, giờ đã có `greet.py`. Gõ `q` ở terminal 1.

**Bước 6. Chạy lại và từ chối plan.** Chạy `./run_s13.sh 6c` lần nữa. Ở bước 4, dán dòng này thay cho prompt 2:

```text
Reject the plan with review_plan. Feedback: add a docstring. Then end your turn. When the new plan arrives, show it to me and wait for my decision.
```

Alice nộp plan mới có thêm docstring. Lúc này mới dán prompt 2 để duyệt.

#### Demo đầy đủ

**Mục tiêu:** xem Lead tự tạo task và tự chia việc từ một yêu cầu bình thường. Mỗi lần tốn khoảng $0.02–0.03 với Haiku 5.5. Ở đây **không có** bộ đếm và không tự dừng, nên nhớ gõ `q` khi xong.

**Bước 1.** Terminal 1:

```sh
./run_s13.sh
```

**Bước 2.** Dán prompt 1. Lead có hai cách phản ứng, cả hai đều bình thường:

- **Dừng lại hỏi bạn:** nhập `Go ahead.`
- **Làm luôn:** prompt 1 đã nói rõ team hai người, nên Lead có thể coi đó là đồng ý. Khi đó bỏ qua `Go ahead.`

**Bước 3.** Chờ một đến hai phút và tìm: ba dòng `[create]`, dòng `[update]` (task cuối phải chờ hai task đầu), hai dòng `[teammate] ... spawned`, `[unblocked]`, `[idle] ... claimed`. Tên teammate do Lead tự đặt.

**Bước 4.** Nếu chưa thấy `[all teammates shut down]` thì nhập `Shut down all teammates.` Đôi khi Lead tự cho team nghỉ khi hết việc.

**Bước 5.** Gõ `q`, rồi chạy thử test mà các agent đã viết:

```sh
cd "$(ls -d ~/s13-demos/*/ | tail -1)" && ls && python3 -m unittest
```

Nếu báo `Ran 0 tests`, xem tên file test trong kết quả `ls` rồi chạy `python3 -m unittest <tên file>`. Gõ `cd -` để quay lại repo.

#### Khi gặp trục trặc

| Hiện tượng | Nguyên nhân và cách xử lý |
|---|---|
| Lỗi `401` | Key sai hoặc đã bị xóa. Kiểm tra `ANTHROPIC_API_KEY` |
| `Your credit balance is too low` | Hết credit. Nạp thêm ở [trang Billing](https://platform.claude.com/spending/billing) |
| Lỗi `404` | Sai `ANTHROPIC_BASE_URL` hoặc `MODEL_ID`, so lại với [Cấu hình model](#cấu-hình-model) |
| `[idle] ... resuming` lặp lại với cùng một task | Model quên [`complete_task`](code.py#L311). Nhập `q` |
| `this lab used all of its ... requests` | Chạm ngân sách. Nhập `q` rồi chạy lại bài |
| `RateLimitError, retrying in 5s` | Model đang quá tải. Script tự thử lại |
| Lead không gọi đúng tool | Nhập lại prompt đó |

Lỗi lặp `resuming` cũng là một ví dụ hay: runtime tin vào **trạng thái task**, không tin vào lời model nói.

**Muốn thử model khác** cho 6a, 6b hoặc 6c thì đặt biến [`MODEL`](code.py#L53), không cần sửa `.env`. Ví dụ Sonnet 5.6, giá mỗi token gấp 20 lần Haiku:

```sh
MODEL=claude-sonnet-5-6 ./run_s13.sh 6a
```

### Bài 7. Đọc test

**Mục tiêu:** dùng test để hiểu các tình huống khó.

**Bước 1. Chạy** một test. Log in ra là của chính tình huống đó:

```sh
./run_s13.sh 7
```

**Bước 2. Bạn sẽ thấy** `OK`, và các dòng này:

```text
[bus] alice -> lead: (result) Work is not complete yet.
[bus] alice -> lead: (idle_notification) Waiting for more work.
[idle] alice resuming task_b1e20ba7: Finish the report    ← chưa complete_task nên bị gọi làm tiếp
```

Đây là tình huống model nói xong lượt nhưng chưa hoàn thành task.

**Bước 3. Mở code của test:** trong `tests/test_agent_teams_runtime.py`, tìm [`test_idle_teammate_resumes_owned_task`](../tests/test_agent_teams_runtime.py#L1564). Đọc phần chuẩn bị ở đầu và các lệnh `assert` ở cuối.

**Bước 4. Chạy thêm ba test khác**, mỗi test ứng với một mục đã học:

| Tên test | Nói về |
|---|---|
| [`test_idle_claim_is_atomic_across_teammates`](../tests/test_agent_teams_runtime.py#L1495) | Hai người rảnh cùng giành một task (2.5) |
| [`test_plan_approval_cannot_cross_assignment_boundary`](../tests/test_agent_teams_runtime.py#L1827) | Plan cũ không mở cổng cho việc khác (2.7) |
| [`test_shutdown_response_must_come_from_requested_teammate`](../tests/test_agent_teams_runtime.py#L1000) | Chỉ đúng người mới trả lời được yêu cầu shutdown (2.7) |

Thay tên test vào cuối lệnh này:

```sh
.venv/bin/python -m unittest tests.test_agent_teams_runtime -k test_idle_claim_is_atomic_across_teammates
```

<details>
<summary>Lệnh mà script chạy</summary>

<!-- practice:7 -->
```sh
.venv/bin/python -m unittest tests.test_agent_teams_runtime -k test_idle_teammate_resumes_owned_task
```

</details>

---

## Phần 4. Lỗi hay gặp

**Lead định tạo teammate thứ hai nhưng bị báo `Blocked by` hoặc `cannot claim`.**
[`spawn_teammate`](code.py#L1442) với một task đang bị chặn sẽ thất bại. Đến khi task được mở khóa, teammate đang rảnh thường nhận mất trước khi Lead kịp tạo người mới. Đây là hành vi đúng thiết kế. Muốn thấy hai người chạy song song thì phải có ít nhất hai task độc lập, như ở bài 6b.

**Lead bảo teammate dừng nhưng nó vẫn làm tiếp task.**
Tin nhắn thường không thu hồi task. Teammate vẫn là chủ, nên khi IDLE nó sẽ làm tiếp phần còn dở. Muốn dừng hẳn thì dùng [`request_shutdown`](code.py#L1465), khi đó task dở được trả về bảng việc.

**Dán prompt nhiều dòng thì chạy sai.**
Mỗi dòng bị coi là một yêu cầu riêng, và các dòng sau bị kẹt đến lần Enter kế tiếp. Hãy viết prompt trên một dòng.

**Teammate nhận nhầm task của lần chạy trước.**
`.tasks/` còn trên đĩa sau khi thoát. Dùng thư mục demo mới cho mỗi lần chạy.

**Không tạo được worktree.**
Thư mục đang đứng phải là gốc của một git repo và có ít nhất một commit.

**Teammate biến mất giữa chừng.**
Gọi API lỗi (hết credit, quá giới hạn request) là teammate dừng luôn. Tìm dòng `[bus] ... (error)`.

---

## Phần 5. Tự kiểm tra

Trả lời trước rồi mới mở đáp án.

<details>
<summary>1. Teammate khác subagent ở điểm cốt lõi nào?</summary>

Teammate không thoát khi xong việc. Nó giữ `messages` và chờ việc mới ở pha IDLE, đến khi được shutdown.
</details>

<details>
<summary>2. Vì sao tách <code>result</code> và <code>idle_notification</code>?</summary>

Chúng trả lời hai câu hỏi khác nhau: "làm được gì" và "có rảnh không". Một chữ "xong" không nói rõ được cả hai.
</details>

<details>
<summary>3. Vì sao <code>scan_unclaimed_tasks</code> đã lọc rồi mà <code>claim_task</code> vẫn kiểm tra lại?</summary>

Giữa lúc liệt kê và lúc nhận, người khác có thể đã nhận task. Chỉ kiểm tra bên trong lock, ngay trước khi ghi, mới đáng tin.
</details>

<details>
<summary>4. Alice đang IDLE, cùng lúc có <code>shutdown_request</code> và một task mới. Chuyện gì xảy ra?</summary>

Vòng lặp IDLE luôn xem inbox trước, nên khi yêu cầu shutdown đã nằm trong inbox, Alice sẽ tắt và để task mới lại cho người khác.
</details>

<details>
<summary>5. "Chờ người dùng xác nhận" và "chờ duyệt plan" khác nhau thế nào về độ chắc chắn?</summary>

Cái đầu là lời dặn trong prompt, model có thể làm sai. Cái sau do code cưỡng chế, tool bị chặn dù model có gọi.
</details>

<details>
<summary>6. Worktree có giúp chạy an toàn code lạ không?</summary>

Không. Nó chỉ tách thư mục và nhánh git. Lệnh shell vẫn chạm được tới phần còn lại của máy.
</details>

### Bài tập mở rộng

1. Thêm tool `broadcast` để Lead gửi một tin cho mọi teammate.
2. Cho teammate thử lại vài lần khi API lỗi, thay vì dừng ngay.
3. Thêm trường `priority` cho Task và cho [`claim_next_task`](code.py#L1145) ưu tiên task quan trọng hơn.

**Tiếp theo:** [s14 — MCP](../s14_mcp_plugin/README.md), kết nối tool từ dịch vụ bên ngoài.
