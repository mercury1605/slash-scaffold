# Hướng dẫn slash-scaffold cho dự án cá nhân và nhóm sinh viên

> Bản tiếng Việt tóm tắt cho người mới. Bản đầy đủ và luôn cập nhật nhất là [README tiếng Anh](../../README.md).

`slash-scaffold` là plugin Claude Code thêm lệnh `/scaffold`. Bạn trả lời vài câu hỏi trắc nghiệm, plugin sẽ tạo một dự án **chạy được, có test, có hướng dẫn cho Claude** ngay từ phút đầu, và chỉ báo xong khi cài đặt, lint, kiểm tra kiểu, build và test đều qua.

## 1. Cài đặt

Trong Claude Code:

```
/plugin marketplace add mercury1605/slash-scaffold
/plugin install slash-scaffold@slash-scaffold
```

Mặc định mọi thứ chạy trên laptop, không cần Docker hay tài khoản cloud (dùng SQLite).

## 2. Tạo dự án mới

Mở Claude Code trong **một thư mục trống**, rồi chạy:

```
/slash-scaffold:scaffold ứng dụng quản lý việc cần làm cho môn công nghệ phần mềm
```

Bạn sẽ được hỏi tối đa ba đợt câu hỏi (bấm chọn): nền tảng, kiến trúc, làm một mình hay theo nhóm, cơ sở dữ liệu, mức kiểm tra, mức harness cho Claude. Trước khi ghi file, plugin hiện bản tóm tắt mọi lệnh và file sẽ tạo, và chờ bạn đồng ý.

Muốn bỏ qua câu hỏi, truyền đáp án dạng `key=value`:

```
/slash-scaffold:scaffold todo-api stack=fastapi arch=modular-monolith db=sqlite harness=standard --yes
```

### Chọn nền tảng

| Nền tảng | Hợp với | Trạng thái |
| --- | --- | --- |
| `nextjs-fullstack` (Next.js 16) | web full-stack trong một dự án | ổn định |
| `fastapi` (Python 3.12+, uv) | API bằng Python | ổn định |
| `nestjs-api` (NestJS 12) | API bằng TypeScript | ổn định |
| `react-spa` (React 19, Vite 8) | giao diện chạy trên trình duyệt, không có database | ổn định |

Frontend và backend trong **một repo**: chọn `fastapi` hoặc `nestjs-api` rồi chọn "2" ở câu hỏi Parts (số phần chạy riêng; hoặc truyền `layout=monorepo`). Bạn được `apps/api` và `apps/web`, một `CLAUDE.md` và `.claude/` ở gốc, một workflow CI có hai job. Chỉ dùng SQLite. Trong `apps/web`, copy `.env.example` thành `.env.local` để nối hai app.

Nhiều service ở **nhiều repo riêng** (thử nghiệm): chạy `/slash-scaffold:scaffold hub` trong thư mục cha để tạo `hub/` (ngữ cảnh chung), rồi chạy `/slash-scaffold:scaffold hub=../hub` trong thư mục của từng service. Xem `skills/scaffold/references/hub.md`.

Muốn tách **hai repo**: tạo `react-spa` ở một thư mục, `nestjs-api` hoặc `fastapi` ở thư mục khác. Trong frontend, copy `.env.example` thành `.env.local` và đặt `VITE_API_URL` trỏ đến API (ví dụ `http://localhost:3000/api`). Mặc định, `react-spa` lưu việc cần làm trong `localStorage` của trình duyệt. API do plugin tạo cho phép sẵn origin `http://localhost:5173` (CORS); khi deploy, đặt `CORS_ORIGINS` thành địa chỉ của frontend.

### Chọn kiến trúc

- **Modular monolith** (chia theo tính năng): mỗi tính năng một thư mục, dễ chia việc cho từng thành viên.
- **Layered** (chia theo tầng): controllers, services, repositories. Dễ hiểu cho người mới.

Cả hai đều có sẵn "lát cắt mẫu" `tasks` (CRUD kèm test): cả nhóm và Claude sao chép nó mỗi khi thêm tính năng mới.

### Mức harness cho Claude

- **Minimal**: `CLAUDE.md` ghi lệnh, định nghĩa "xong", quy tắc kiến trúc.
- **Standard**: thêm hook chặn sửa `.env` và lockfile, subagent `verifier`, `REVIEW.md`, thư mục `specs/`, và hai lệnh `/plan-feature`, `/check`.
  Hai hook tùy chọn (mặc định tắt, `hooks=stop-verify,guard-harness`): chạy `/check` khi Claude kết thúc một lượt có sửa file, và chặn Claude sửa settings, hook, agent và lệnh verify của chính nó (chỉ chặn công cụ Edit/Write, chưa chặn lệnh Bash: đây là lớp cản, chưa phải ranh giới an toàn). Cần Claude Code 2.1.295 trở lên.
- **Full**: thêm `intent/` và `/capture-intent` để đi từ ý tưởng đến spec rồi đến code.
- **Reviewer** (`roles=review`, tùy chọn, chỉ với Standard hoặc Full): thêm subagent `reviewer` chỉ đọc, review diff so với spec và trả về `pass` hoặc `needs-changes`, tối đa 2 vòng.
- **Công cụ của team** (`tools=jira,github`, tùy chọn, chỉ với project có sẵn và mức Standard hoặc Full): Claude đọc issue, pull request qua `gh` và đọc ticket Jira bằng `/ticket PROJ-123` để viết nháp spec. Các lệnh và tool thay đổi dữ liệu đã biết đều hỏi trước. Phần Jira chưa được thử với Jira thật.
- **Team kit** (chọn thêm khi làm nhóm): bảng phân công, `CODEOWNERS`, mẫu PR và issue, hook chặn lệnh deploy/migration, `/postmortem`.

## 3. Dự án có sẵn

Chạy `/scaffold` trong thư mục đã có code (retrofit). Plugin **không bao giờ ghi đè, di chuyển hay xóa file của bạn**. Nếu file đã tồn tại, bản mới được ghi cạnh nó dạng `<file>.scaffold-proposed` để bạn so sánh bằng `diff` rồi đổi tên nếu muốn dùng.

Lệnh, điều kiện "xong" và các lỗi hay gặp nằm trong `.claude/rules/slash-scaffold.md`. Claude Code đọc file này cùng với `CLAUDE.md` hoặc `AGENTS.md` của bạn, nên hai file đó được giữ nguyên.

Quyền trong `.claude/settings.json`: cho chạy sẵn các lệnh kiểm tra của dự án, hỏi trước khi `git push`, chặn đọc file `.env` (trừ `.env.example`) và chặn sửa thư mục `vendor` hoặc code sinh tự động đã commit. `.worktreeinclude` giúp worktree mới của Claude Code có sẵn các file `.env` bị gitignore.

Plugin chỉ hỏi một lượt (lỗi hay gặp, file không được đụng, bước cần bạn duyệt), rồi in kế hoạch: file sẽ tạo, file đề xuất, thay đổi trong `.claude/settings.json`. Chưa có gì được ghi cho đến khi bạn đồng ý (hoặc truyền `--yes`).

Dự án tạo bằng bản cũ có thể nâng cấp bằng `/slash-scaffold:scaffold upgrade`.

## 4. Quy trình làm việc hằng ngày

1. `/capture-intent` (mức Full): biến ý tưởng thô thành một file intent.
2. `/plan-feature`: Claude lập kế hoạch trước khi code và lưu thành spec trong `specs/`.
3. Cài đặt tính năng, sao chép cách làm của lát cắt `tasks`.
4. `/check`: chạy mọi kiểm tra; subagent `verifier` kiểm tra lại với ngữ cảnh mới.
5. Mở pull request. `REVIEW.md` và mẫu PR cho người review biết cần xem gì.

## 5. Làm việc theo nhóm 3 đến 5 người

1. **Chia phần sở hữu.** Mở `docs/team.md` trong dự án, điền mỗi module (hoặc tầng) một người phụ trách, rồi thay `@github-username` trong `.github/CODEOWNERS` bằng tên GitHub thật. Người sở hữu review mọi PR đụng vào phần của mình.
2. **Bảo vệ nhánh `main` (làm một lần trên GitHub).** Settings, Branches, tạo rule cho `main`: yêu cầu pull request và ít nhất 1 approval, yêu cầu review từ Code Owners, yêu cầu CI xanh, chặn force push.
3. **Mỗi thay đổi một nhánh**: `feat/<tên>`, `fix/<tên>`, `docs/<tên>`. Không commit thẳng vào `main`. Commit theo [Conventional Commits](https://www.conventionalcommits.org/), ví dụ `feat(tasks): add due dates`.
4. **Chạy Claude song song không đè file nhau**: mỗi người dùng một worktree riêng, ví dụ `claude --worktree feat-ten-ban`.
5. **Thống nhất phần dùng chung trước** (schema database, hàm dùng chung, hợp đồng API) và sửa chúng trong một PR nhỏ riêng, vì mọi người phụ thuộc vào đó.
6. **Quy tắc chung của cả nhóm đặt trong `CLAUDE.md`**, không đặt trong prompt cá nhân.
7. **Khi có sự cố đã sửa xong**, chạy `/postmortem <chuyện gì đã xảy ra>` để lưu bài học (không đổ lỗi) vào `lessons/`.
8. **Deploy và migration do người chạy**: hook `block_deploy.py` chặn Claude tự chạy chúng. Claude chuẩn bị thay đổi và báo lệnh, một thành viên chạy sau khi review.

## 6. Mẹo

- Commit file `scaffold.lock.json`: nó ghi lại lựa chọn và phiên bản công cụ để nâng cấp sau này.
- Gặp lỗi hoặc muốn một nền tảng mới? Mở issue trên GitHub.
