# 项目管理操作手册

> 对应分工中的「项目管理」一项：**创建 GitHub 仓库、邀请成员、维护任务分工与合并规则；
> 最终整合、版本发布和提交材料检查**。下面每一步都给出点哪里、看到什么算成功。

## 1. 创建 GitHub 仓库

1. 浏览器打开 `https://github.com`，登录你的账号。
2. 点右上角 **`+`** → **`New repository`**。
3. 按下表填写：

| 字段 | 填什么 |
|---|---|
| Owner | 你的账号（或新建一个 Organization） |
| Repository name | 例如 `pydriller-libcst-fix-regression`（英文短横线命名） |
| Description | 缺陷修复提交是否伴随回归测试的实证研究 |
| Public / Private | 课程作业选 **Private** 或 **Public** 均可（要公开就 Public） |
| Add a README | **不勾**（本地已有 README，勾了会冲突） |
| Add .gitignore / license | **都不选**（本地已有 `.gitignore`） |

4. 点 **`Create repository`**。
5. **这一步先不用做**：刚建好的空仓库里没有任何分支，此时设置里默认分支下拉框是空的/灰的，改不了。
   等 §2 执行 `git push -u origin main` 推上 `main` 后，GitHub 会自动把 `main` 设为默认分支。
   若之后发现不是，按 §2.1 改。

**检查点**：仓库页面能看到新建的空仓库，并给出 `…or push an existing repository from the command line` 提示。

> 为什么不用在这里改：GitHub 的「默认分支」指向一个**已存在的分支**；空仓库没分支就无从选择。
> 本地仓库已经是 `main` 分支，首次推送的分支即会被自动设为默认分支。

## 2. 推送本地仓库并打标签

本地项目已初始化 git（`main` 分支）。本仓库已绑定远程 `origin`：
`https://github.com/YYiee/pydriller-libcst-fix-regression.git`。
若为全新环境，先绑定再推送；已绑定则跳过第一行：

```bash
git remote add origin https://github.com/YYiee/pydriller-libcst-fix-regression.git   # 已绑定则跳过
git push -u origin main
git push origin --tags
```

**检查点**：刷新 GitHub 页面能看到全部文件；`Tags` 里能看到 `v1.0.0`。

> ⚠️ GitHub 已不再接受账号密码推送。若弹窗让你填 `Username` / `Password`，
> 密码位置必须填**个人访问令牌（PAT）**，做法见 §2.2；若弹窗有
> `Sign in with your browser` 按钮，点它用浏览器授权也可以。

### 2.1 如果默认分支不是 `main`（怎么改）

多数情况推完 `main` 后不需要做；只有仓库首页左上角分支选择器显示的不是 `main`（例如 `master`）时：

1. 浏览器打开仓库主页 `https://github.com/<你的用户名>/<仓库名>`。
2. 点页面顶部标签栏最右侧的 **`Settings`**（齿轮图标；窗口窄时在顶部 **`…`** 菜单里）。
   **检查点**：网址末尾变成 `/settings`，左侧出现一列菜单。
3. 左侧菜单点 **`General`**（一般默认就在这一页）。
4. 往下滚动，找到 **`Default branch`** 一栏：
   - 新版界面：在页面靠上的 `Default branch` 区域，标题右侧有一个**铅笔/双向箭头**小图标；
   - 若没看到：左侧菜单点 **`Branches`**，页面顶部的 `Default branch` 区域是同一个设置。
5. 点那个铅笔/切换图标 → 下拉框里选 **`main`** → 点 **`Update`**（或 `Change default`）。
6. **检查点**：回到仓库主页，左上角分支选择器显示 `main`。

**常见卡住的情况**

| 现象 | 原因 | 怎么办 |
|---|---|---|
| 设置页里看不到 `Default branch`，或下拉框是灰的/空的 | 仓库还没有任何分支（没 push 成功） | 先按 §2 跑通 `git push -u origin main`，回来就有了 |
| 下拉框里只有 `master`，没有 `main` | `main` 还没推上去 | 本地确认 `git branch` 显示 `main` 后执行 `git push -u origin main` |
| 点 `Update` 提示没权限 | 不是仓库 Owner 或没有 admin 权限 | 确认用创建仓库的账号登录 |
| 找不到 `Settings` 标签 | 窗口太窄被折叠 | 点顶部标签栏末尾的 `…`，或把浏览器窗口拉宽 |

### 2.2 推送时登录：用个人访问令牌（PAT）当密码

适用于弹窗只问 `Username` / `Password`、或报
`Invalid username or token. Password authentication is not supported` 的情况。

**第一次：在 GitHub 网页生成令牌（约 2 分钟）**

1. 浏览器登录 GitHub → 右上角**头像** → **`Settings`**。
2. 左侧菜单拉到最底 → **`Developer settings`**。
3. 左侧 **`Personal access tokens`** → **`Tokens (classic)`**。
4. 右上 **`Generate new token`** → **`Generate new token (classic)`**（可能要求再输一次密码）。
5. 填写：`Note` 填 `push-to-github`；`Expiration` 选 `7 days`；权限列表勾第一行 **`repo`**。
6. 拉到底点绿色 **`Generate token`**，复制页面上 `ghp_` 开头的那串（**只显示一次**，先别关页面）。

**第二次：推送**

在 Git Bash 里执行（先确认在项目文件夹，提示符末尾有 `开源软件基础 (main)`）：

```bash
git push -u origin main
```

- 弹窗 `Username for 'https://github.com'` → 填 `YYiee` → OK
- 弹窗 `Password for 'https://YYiee@github.com'` → 粘贴 `ghp_...` 令牌 → OK
  （密码框/终端里**不显示任何字符**是正常的，粘贴一次即可，不要重复粘贴）
- 若不在弹窗、而是在终端里直接问：输入 `YYiee` 回车，再粘贴令牌回车。

**检查点**：输出出现 `* [new branch]  main -> main`；刷新仓库页面能看到 `README.md`、`data`、`docs`、`src`、`thesis`；`git ls-remote origin` 能列出 `refs/heads/main`。

**常见报错**

| 现象 | 原因 | 怎么办 |
|---|---|---|
| `Invalid username or token` | 密码位置填了登录密码，或令牌复制不完整/已过期 | 重新生成一个令牌，完整粘贴 `ghp_...` |
| `Password authentication is not supported` | 同上，填的不是令牌 | 用令牌重试 |
| `Repository not found` | 地址错，或令牌没勾 `repo` 权限 | `git remote -v` 检查地址；重新生成带 `repo` 权限的令牌 |
| 想清掉记错的密码 | — | 打开「凭据管理器」→ `Windows 凭据` → 找 `git:https://github.com` → 删除 |
| `please complete authentication in your browser...` 后出现 `已取消一个任务` / `Recv failure: Connection was reset` | 网络到 github.com 被重置/超时，浏览器授权没走完（不是命令或令牌错） | 先用浏览器打开 `https://github.com` 确认能通；换手机热点重试；有代理软件时执行 `git config --global http.proxy http://127.0.0.1:7890`（端口按软件），再重跑 `git push -u origin main` |

> 令牌等同于密码：不要发到群里、不要截图、用完 7 天后自动失效。

## 3. 邀请成员

1. 进入仓库 → **`Settings`** → 左侧 **`Collaborators`**（新界面在 `Collaborators and teams`）。
2. 点 **`Add people`**，输入成员的 GitHub 用户名或绑定的邮箱，选择权限 **Write**，发出邀请。
3. 成员的邮箱/通知里点接受邀请；把链接也发到组群让对方确认。

**检查点**：邀请列表里 4 位成员状态变成 `Accepted`（已接受）。

## 4. 保护 `main` 分支（强制 PR 合入）

1. 进入 **`Settings`** → 左侧 **`Branches`** → 点 **`Add branch protection rule`**（或 `Add classic branch protection rule`）。
2. `Branch name pattern` 填 `main`，勾选：
   - `Require a pull request before merging`
   - `Require approvals` 设为 **1**
   - `Require conversation resolution before merging`
3. 点 **`Create`**。

**检查点**：成员直接 `git push origin main` 会被拒绝，提示受保护。

## 5. 建立任务分工与验收看板

1. 进入仓库 → **`Issues`** → **`New issue`**，按下面的模板给每位成员建 1 条主任务：
   标题 `[A] 数据采集与说明`、`[B] 缺陷修复提交识别与标注`、`[C] LibCST 测试变更识别`、
   `[D] 统计分析与图表`、`[E] 工具集成与复现`。
2. 正文写清：交付物清单（照 `docs/team_workflow.md` §2）、验收标准（§4 交接物约定）、截止日期。
3. 进入 **`Projects`** → 新建看板 → 列为 `待办 / 进行中 / 待评审 / 已完成`，把 5 条 Issue 拖入 `待办`。
4. 给每条 Issue 的负责人：`Assignees` 选对应成员；`Labels` 选模块或 `task`。

**检查点**：5 条 Issue 都有人负责、有验收标准、在看板上有列。

## 6. 合并规则的执行（A 日常）

- 收到 PR 后，看：①是否只动本模块；②是否 @ 了受影响的下游负责人；③检查清单项是否满足。
- 评审通过后点 **`Squash and merge`** → 确认 → 删来源分支。
- 每周向群内同步一次：已完成 Issue、进行中 Issue、阻塞项。

## 7. 版本发布

1. 确认 `main` 最新、`python -m pytest tests -q` 全部通过。
2. GitHub 仓库页右侧 **`Releases` → `Draft a new release`**。
3. `Choose a tag` 填 `v1.0.0`（或下一版本号）→ `Create new tag on publish`；
   `Release title` 填一句简短标题；正文粘贴 §8 的检查清单结果 → **`Publish release`**。

## 8. 提交材料检查清单（A 最终整合时逐项勾选）

> 下列检查项供最终整合与发布时逐项核对（数据项可先行核对，其余项待各模块合入后核对）。

- [ ] `data/raw/` 四个 CSV + `MANIFEST.json` 齐全，SHA-256 校验通过（`docs/run_guide_collection.md` §6）
- [ ] `data/processed/commits_classified.csv`、`fix_test_analysis.csv` 存在且行数一致
- [ ] `data/labels/` 四套标注集齐全，最终独立测试集 test3 与开发集不重叠
- [ ] `reports/tables/` 7 张主表 + `validation*` 指标表齐全
- [ ] `reports/figures/` 9 张图齐全
- [ ] `reports/summary.md` 与 `python run.py report` 重新生成结果一致
- [ ] `python -m pytest tests -q` 全部通过
- [ ] 论文 docx 可按模板正常打开；封面信息已填；目录已「更新域」
- [ ] 论文中数字与 `reports/tables/*.csv` 一致（抽查 3 处：总体 42.9%、分项目 50.0%/19.8%/60.6%、test3 指标）
- [ ] 五名成员均有 GitHub 提交记录；每人至少有 1 个 PR 被合入
- [ ] 大文件未入库：`git ls-files | grep -E '^(repos|\.deps|\.venv)/'` 无输出
- [ ] 提交包装：排除 `repos/`、`.deps/`、`.venv/` 后打包，或直接给仓库链接 + tag

## 9. 常见问题

| 现象 | 怎么处理 |
|---|---|
| `git push` 被拒 `protected branch` | 正常，说明分支保护生效；改走分支 + PR |
| 成员 push 时反复要密码 | 让对方在 Git 凭据管理器里用浏览器登录授权一次 |
| 仓库里有 `repos/`、`.deps/` 被传上去 | 在本地确认 `.gitignore` 已含它们，`git rm -r --cached repos .deps` 后提交 |
| 成员挂不上看板/拖不动卡片 | 把对方加为仓库 Collaborator 后在 Projects 权限里给 Write |
| `MANIFEST.json` 校验不通过 | 数据快照被改过，重新执行采集或用 git 恢复 `data/raw/` |
