# Hướng dẫn slash-scaffold cho dự án cá nhân và nhóm sinh viên

> Bản tiếng Việt tóm tắt cho người mới. Bản đầy đủ và luôn cập nhật nhất là [README tiếng Anh](../../README.md).

`slash-scaffold` là plugin Claude Code thêm lệnh `/scaffold`. Plugin đọc dự án **đã có** của bạn, hỏi một lượt câu hỏi trắc nghiệm, in kế hoạch, rồi thêm bộ hướng dẫn và công cụ cho Claude dựa trên chính các lệnh của dự án. Plugin không ghi đè file nào của bạn và chỉ báo xong khi các kiểm tra trước đó đang qua vẫn qua.

Từ bản 0.8.0, `/scaffold` không tạo dự án mới nữa.

## 1. Cài đặt

Cần Claude Code 2.1.295 trở lên và Python 3.9 trở lên. Không cần Docker hay tài khoản cloud. Trong Claude Code:

```
/plugin marketplace add mercury1605/slash-scaffold
/plugin install slash-scaffold@slash-scaffold
```

## 2. Dùng trong dự án

Chưa có dự án? Tạo bằng công cụ của framework (`npx create-next-app@latest`, `npm create vite@latest`, `uv init`, ...), thêm một linter và một test, commit, rồi mới chạy `/scaffold`.

Mở Claude Code trong thư mục dự án và chạy:

```
/slash-scaffold:scaffold
```

Plugin chỉ hỏi một lượt (lỗi hay gặp, file không được đụng, bước cần bạn duyệt, công cụ của team), rồi in kế hoạch: file sẽ tạo, file đề xuất, thay đổi trong `.claude/settings.json`. Chưa có gì được ghi cho đến khi bạn đồng ý.

Muốn bỏ qua câu hỏi, truyền đáp án dạng `key=value` và `--yes`:

```
/slash-scaffold:scaffold harness=full team=team tools=github --yes
```

### Mức harness cho Claude

- **Minimal**: file `.claude/rules/slash-scaffold.md` ghi lệnh, định nghĩa "xong" và các lỗi hay gặp.
- **Standard** (mặc định): thêm hook chặn sửa `.env` và lockfile, subagent `verifier`, `REVIEW.md`, thư mục `specs/`, và hai lệnh `/plan-feature`, `/check`.
- **Full**: thêm `intent/` và `/capture-intent` để đi từ ý tưởng đến spec rồi đến code.

Phần tùy chọn, mặc định tắt:

- **Team kit** (`team=team`): bảng phân công, `CODEOWNERS`, mẫu PR và issue. Với mức Standard hoặc Full có thêm hook chặn lệnh deploy/migration và `/postmortem`.
- **Công cụ của team** (`tools=jira,github`, mức Standard hoặc Full): Claude đọc issue, pull request qua `gh` và đọc ticket Jira bằng `/ticket PROJ-123` để viết nháp spec. Các lệnh và tool thay đổi dữ liệu đã biết đều hỏi trước. Phần Jira chưa được thử với Jira thật.
- **Reviewer** (`roles=review`, mức Standard hoặc Full): subagent `reviewer` chỉ đọc, review diff so với spec và trả về `pass` hoặc `needs-changes`, tối đa 2 vòng.
- **Hook thêm** (`hooks=stop-verify,guard-harness`, mức Standard hoặc Full): chạy `/check` khi Claude kết thúc một lượt có sửa file, và chặn Claude sửa settings, hook, agent và lệnh kiểm tra của chính nó (chỉ chặn công cụ Edit/Write, chưa chặn lệnh Bash: đây là lớp cản, chưa phải ranh giới an toàn).

## 3. File của bạn được giữ nguyên

Plugin **không bao giờ ghi đè, di chuyển hay xóa file của bạn**. Nếu file đã tồn tại, bản mới được ghi cạnh nó dạng `<file>.scaffold-proposed` để bạn so sánh bằng `diff` rồi đổi tên nếu muốn dùng.

Lệnh, điều kiện "xong" và các lỗi hay gặp nằm trong `.claude/rules/slash-scaffold.md`. Claude Code đọc file này cùng với `CLAUDE.md` hoặc `AGENTS.md` của bạn, nên hai file đó được giữ nguyên.

Với mức Standard hoặc Full, quyền trong `.claude/settings.json`: cho chạy sẵn các lệnh kiểm tra của dự án, hỏi trước khi `git push`, chặn đọc file `.env` (trừ `.env.example`). Hook chặn sửa thư mục `vendor` hoặc code sinh tự động đã commit. `.worktreeinclude` giúp worktree mới của Claude Code có sẵn các file `.env` bị gitignore.

Dự án tạo hoặc thiết lập bằng bản cũ có thể nâng cấp bằng `/slash-scaffold:scaffold upgrade`.

Kiểm tra harness còn hoạt động không bằng `/slash-scaffold:scaffold doctor` (chỉ đọc). Gỡ bằng `/slash-scaffold:scaffold remove`: lệnh in kế hoạch, hỏi bạn, rồi chỉ xóa file do plugin tạo mà chưa ai sửa. File bạn đã sửa, và file do bản trước 0.8.0 tạo, được giữ lại để bạn tự quyết định.

Nhiều service ở **nhiều repo riêng** (thử nghiệm): chạy `/slash-scaffold:scaffold hub` trong thư mục cha để tạo `hub/` (ngữ cảnh chung), rồi chạy `/slash-scaffold:scaffold hub=../hub` trong thư mục của từng service. Xem `skills/scaffold/references/hub.md`.

## 4. Quy trình làm việc hằng ngày

1. `/capture-intent` (mức Full): biến ý tưởng thô thành một file intent.
2. `/plan-feature`: Claude lập kế hoạch trước khi code và lưu thành spec trong `specs/`.
3. Cài đặt tính năng. Hook chặn sửa `.env` và lockfile, và format file vừa sửa nếu dự án có kiểm tra format.
4. `/check`: chạy mọi kiểm tra; subagent `verifier` kiểm tra lại với ngữ cảnh mới.
5. Mở pull request. `REVIEW.md` và mẫu PR (có khi dùng team kit) cho người review biết cần xem gì.

## 5. Làm việc theo nhóm 3 đến 5 người

1. **Chia phần sở hữu.** Mở `docs/team.md` trong dự án, điền mỗi module (hoặc tầng) một người phụ trách, rồi thay `@github-username` trong `.github/CODEOWNERS` bằng tên GitHub thật. Người sở hữu review mọi PR đụng vào phần của mình.
2. **Bảo vệ nhánh `main` (làm một lần trên GitHub).** Settings, Branches, tạo rule cho `main`: yêu cầu pull request và ít nhất 1 approval, yêu cầu review từ Code Owners, yêu cầu CI xanh, chặn force push.
3. **Mỗi thay đổi một nhánh**: `feat/<tên>`, `fix/<tên>`, `docs/<tên>`. Không commit thẳng vào `main`. Commit theo [Conventional Commits](https://www.conventionalcommits.org/), ví dụ `feat(tasks): add due dates`.
4. **Chạy Claude song song không đè file nhau**: mỗi người dùng một worktree riêng, ví dụ `claude --worktree feat-ten-ban`.
5. **Thống nhất phần dùng chung trước** (schema database, hàm dùng chung, hợp đồng API) và sửa chúng trong một PR nhỏ riêng, vì mọi người phụ thuộc vào đó.
6. **Quy tắc chung của cả nhóm đặt trong `.claude/rules/slash-scaffold.md` hoặc `CLAUDE.md`**, không đặt trong prompt cá nhân.
7. **Khi có sự cố đã sửa xong**, chạy `/postmortem <chuyện gì đã xảy ra>` để lưu bài học (không đổ lỗi) vào `lessons/`.
8. **Deploy và migration do người chạy**: hook `block_deploy.py` chặn Claude tự chạy chúng. Claude chuẩn bị thay đổi và báo lệnh, một thành viên chạy sau khi review.

## 6. Mẹo

- Commit file `scaffold.lock.json`: nó ghi lại lựa chọn và phiên bản công cụ để nâng cấp sau này.
- Gặp lỗi, hoặc plugin nhận sai lệnh của dự án? Mở issue trên GitHub.
