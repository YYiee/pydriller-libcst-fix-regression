# 缺陷修复提交人工标注规范（B 组使用）

> 版本：`codebook-1.0`（对应规则分类器 `b-rules-1.0.0`，种子 `20261221`）
> 适用对象：pytest、requests、attrs 默认分支的非合并历史提交。  
> 本规范只定义人工标签；不替成员 C 判定测试/断言变化，不替成员 D 下统计结论。

## 1. 一句话判定

**问：这个提交是不是主要在修复既有产品行为中的错误？**  
是填 `1`；明确不是填 `0`；信息不足或功能/修复主次难辨，先填 `uncertain`，不要为了“完成表格”硬猜。

判断对象是**提交的主要目的**，不是它是否叫 `Fix`，不是它有没有同时写测试，也不是代码改动行数多少。

## 2. 判定流程

1. 先读 `pilot_blind.csv`、`dev_blind.csv` 等盲标表中的 `message` 全文；通常首行就给出意图，正文可帮助解释“为什么”。不要看 `*_key.csv`、分类器的规则结果、其他成员的标签或 C 的测试识别结果。
2. 看首行动词和宾语：
   - “修的是产品运行行为”进入下一步；
   - 只修文档、注释、拼写、格式、lint、类型、CI/构建、依赖、发布、测试自身，判 `0`；
   - “新增/允许/支持某功能”，且并非纠正既有错误，判 `0`。
3. 对“修复产品行为”的标题，确认有明确错误或非预期行为被纠正：如崩溃、异常、错误输出、回归、泄漏、安全缺陷，或“修复/正确处理/不再错误…”等表达。只是出现了 `error`、`bug` 名词但说的是新功能或测试名，不能直接判 `1`。
4. 若标题含糊、仅有一个 `fix`、或功能与修错混在一起：查看该提交在产品代码中的 diff；仍不能判定主要目的，填 `uncertain` 并在 `label_note` 写明疑问、在 `needs_discussion` 填 `yes`。可结合同一 PR 的公开说明，但不要用“改没改测试”推断修复性质。
5. 填入 `data/labels/manual_labels_rater_X.csv` 自己名下的行，保持表头与 `sample_id` 不变。只填自己的行，不替别人填。

## 3. 三类判定口径

### 3.1 `1`：缺陷修复提交

- 修复产品代码产生的崩溃、未捕获异常、错误结果、错误状态/行为、数据损坏、泄漏、死锁、竞态、安全漏洞、回归。
- 修复产品对用户可见的**错误**输出/错误信息/退出状态；如果只是调整文案、改进可读性或补全提示风格，按增强/体验改进判 `0`，有争议则 `uncertain`。
- 修复只发生在一部分输入/平台上，但根因是产品行为错误，也算正类。修复不完整仍可判正，只要主要目的确为修错。
- 安全 CVE 等明确属于产品缺陷的修复判 `1`。

### 3.2 `0`：非缺陷修复提交

| 类型 | 例子/说明 |
|---|---|
| 新增功能或支持 | 新增选项、允许新的调用方式、支持新版本；即使同时顺手改了一个错，若无法认定修错是主要目的，按混合样本处理，不凭关键词自动判 1 |
| 重构/清理/性能 | 重命名、移动、简化、删除死代码、仅优化速度，没有要纠正的错误 |
| 文档/拼写/格式/注释 | typo、docstring、README、CHANGELOG、链接、markup、导入格式、空白 |
| lint/类型/静态检查 | flake8、ruff、mypy、pyright、typing、code style，只消除检查告警不是运行时缺陷 |
| CI/构建/发布/依赖 | Travis/AppVeyor/Azure、workflows、打包、版本号、依赖升级；不是产品运行时修复 |
| 测试自身维护 | 只改/新增测试、修 flaky test、测试夹具、doctest、测试期望或 CI 测试矩阵；即使标题说 `Fix test` 也判 0 |
| `Revert ...` | 本版一律判 0，见 §4；不因为被回退的原标题有 `Fix crash` 就判 1 |
| 单纯提问/讨论/占位 | 无具体修复动作或信息不足时不是正类；无法理解可先 `uncertain` |

注意：**“修复测试里的错”不等于“修复产品缺陷”**。例如 `Fix typo in test docstring`、`Fix flaky test`、`Fix test on Python 3.12`、`Fix pytest config for CI` 都判 `0`。反过来，`Fix crash when running tests` 是修复 pytest/requests/attrs 在测试场景下的产品崩溃，属于 `1`；不能只看到 `tests` 词就否决。

### 3.3 `uncertain`：信息不足或边界样本

以下先不硬判：只有 `Fix`/`fixes`/`Fix path`/`Minor fixes`/`misc fixes`/`Fix issue #123` 而看不出修什么；标题同时写 `Add ... and fix ...` 且无法判断主次；兼容性/弃用改动可能只是适配，也可能是修错；被回退的原标题、合并多个主题的提交；issue 编号没有可核实的 issue 类型。  
`label_note` 写“为何不确定、已查看哪些信息”；`needs_discussion=yes`。看产品代码 diff 后能确定主要目的则改为 `0/1` 并更新 note；不能确定的留到组内裁决，不进入最终二值指标，除非裁决给出共识。

## 4. 常见歧义的处理约定

| 情形的例子 | 本版处理 | 理由 |
|---|---|---|
| `Fix typo in docs`、`Fix broken link`、`Fix docs build` | `0` | 文档维护，不是产品行为 |
| `Fix flake8 errors`、`Fix unused imports`、`Fix mypy annotations` | `0` | 静态检查/类型维护 |
| `Fix flaky tests`、`Fix test_no_warnings ...` | `0` | 测试或夹具维护；标题是修测试自身 |
| `Fix crash when ... tests ...`、`Fix memory leak with pytest.raises` | 倾向 `1` | 修的是产品运行时行为，tests 只是触发场景 |
| `Add regression test for #123`、`Add failing test for bug` | `0` | 只是先加测试或复现材料，不是修复产品缺陷本身 |
| `Revert "Fix crash in parser"` | `0` | revert 是独立的撤销活动；若组内改口径需在看指标前统一升版 |
| `Fix #506: Change Support Requests to Donate` | 看 diff；若只是网站/文案/配置则 `0` | issue 编号不是缺陷证据 |
| `Allow ...`、`Support ...`、`Add ...` 带 `(fixes #N)` | 通常 `0`；若实际是纠正错误，需产品 diff 佐证再改 `1`；否则 `uncertain` | Feature Request 也有关闭词，不能凭 `fixes` 字样判断 |
| `Fix URL ...`、`Fix example ...` | 先看是产品 URL 处理错误还是文档链接/示例；前者 `1`，后者 `0`，难辨 `uncertain` | 宾语对象决定意义 |
| `Fix Python 3.12 compatibility`、`Fix deprecation warning` | 若只是适配/消除警告并无既有错误，`0`；若明确修复运行时错误，`1`；否则 `uncertain` | 兼容/升级可能是增强，也可能修错 |
| 标题同时 `Fix crash ...` 与 `and refactor ...` | 若主要目的/首要动作是修错，`1`；主次不可辨 `uncertain` | 按主要目的而非数动作个数 |

规则分类器是辅助抽样工具，**不是标注依据的替代品**。不要为了让分类器得分高而按它的预测填标签；人工判断产品意图，与分类器不一致正是后面误判分析要用的信息。

## 5. 五人如何独立完成

### 5.1 分发

- `pilot_blind.csv` 45 条：五人都要独立填写各自 `manual_labels_rater_i.csv` 的 pilot 45 行。
- `dev_blind.csv`、`test1_blind.csv`、`test2_blind.csv`：每集合 60 条，每人分到 12 条；`test3_blind.csv` 300 条，每人 60 条。每人总计 **141 条**，五人均摊，不设例外。
- 每次按 `assignment_rater_i.csv` 的 `sample_id` 找对应盲标行；盲标文件中的 `project/hash/date/message` 是阅读材料，不要把规则对照写入盲标表。
- 如需查本地 diff，仅查看产品代码 hunk 来判断行为错误；不要查看 C 的结果或把“是否新增测试/断言”当作证据。仓库快照可能在本机 `repos/<project>`，具体以 A 的采集说明为准。

### 5.2 填写格式

只编辑自己的 `manual_labels_rater_i.csv`：

```csv
sample_id,set,annotator_id,manual_label,label_note,needs_discussion
P-001,pilot,rater_1,1,Fix crash on startup; runtime bug,no
P-002,pilot,rater_1,0,docs typo only,no
P-003,pilot,rater_1,uncertain,vague title; need product diff,yes
```

- `manual_label` 首轮只填 `1`、`0`、`uncertain`；不要填 `yes/no`、中文、空格或公式。
- `label_note` 对所有 `uncertain` 必填；对 `0/1` 建议写不超过一句的证据，例如“文档拼写，非产品行为”“运行时崩溃，正类”。
- `needs_discussion` 填 `yes` 或 `no`；不确定/有争议填 `yes`。
- 不要改动 `sample_id`、`set`、`annotator_id`，不要删除别人的行，不要修改 `*_key.csv`。提交前保存为 UTF-8 CSV，可用任意表格软件，但不要把公式或合并单元格写进 CSV。

### 5.3 独立性、锁定与一致性

1. **首轮独立**：五人在未看 key、未互相讨论的情况下各自完成全部初始标签。`rater_1`…`rater_5` 是匿名编号，组内私下记录对应真实成员，不改变工作量。
2. **提交锁定**：五人提交自己的 CSV 后，B 记录文件 SHA-256/提交时间（可放 `data/labels/submission_hashes.csv`）；锁定前不进行组内共识讨论。`*_key.csv` 在锁定前保持私有（`.gitignore` 已阻止误提交；若需上传远程仓库，先确认 key 未进入提交历史）。
3. **一致性**：只在 `pilot` 的 45 条公共样本上，用**独立初标、未裁决前**的数值标签计算观察一致率和 Fleiss’ κ。`uncertain` 或空白的样本按预先规则整项排除，并报告排除数；不要先把少数服从多数改成共识再算一致性，否则人为抬高。
4. **裁决**：`pilot` 非一致/有 uncertain 的样本逐条讨论并写 `adjudication_log.csv`；其余集合唯一标注者的 `uncertain` 或 `needs_discussion=yes` 交第二名成员复核。最后由 B（或组内约定负责人）把最终二值标签写入 `manual_labels.csv`，`label_note` 保留原因；裁决修改的一律有记录，不改别人的原始初标文件。
5. **封存 test3**：`test3` 的初始标签与 key 在 v1.0.0 规则冻结之后才可打开分析。B 只可先看 `pilot/dev` 的标签来修规范/规则；不得据 `test3` 调整规则、阈值、提示词或挑样本。若规则有变，旧 `test3` 作废，重新抽取并记录新版本。

## 6. 工具与文件约定

在项目根目录（本项目实际根）运行，确保 `src` 可导入，如 PowerShell：

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m fixreg.labeling status --labels-dir data/labels --out reports/tables/validation_status.csv
python -m fixreg.labeling agreement --labels-dir data/labels --set pilot --out reports/tables/agreement_pilot.csv
python -m fixreg.labeling consensus --labels-dir data/labels
python -m fixreg.labeling evaluate --labels data/labels/manual_labels.csv --key data/labels/test3_key.csv --out reports/tables/validation_test3_metrics.csv
```

- 文件：`data/labels/<set>_blind.csv`（给标注者）、`<set>_key.csv`（B 保管）、`manual_labels_rater_i.csv`（每人原始初标）、`manual_labels.csv`（裁决后最终共识）、`manual_labels_draft.csv`（脚本草稿，非最终）、`adjudication_queue.csv`（待裁决队列）、`adjudication_log.csv`（裁决记录）、`sampling_manifest.json`（抽样参数与角色）。
- `consensus` 只自动接受：pilot 五人数值标签全一致；其余集合唯一评分者的数值标签。混合/不确定/不一致不会被脚本自动决定，必须人工写入最终共识表。
- 空白标签由 evaluate 排除并报告缺失数。当前 525 条样本均已完成标注与裁决，验证口径见 methodology.md 第 4.4 节。

## 7. 快速自检问题

- 我判的是“是否修产品错误”，还是误把“含有 fix 词/提到 error/有测试”当成证据？
- 我是否看了分类器的 `*_key.csv` 或别人的标签才填？
- 这个提交若只是重构/加功能/改文档/改测试，是否应判 `0`？
- 标题含糊时，我是否按规范填 `uncertain` 并说明理由，而不是猜？
- 我是否只改了自己 rater 的 `manual_label/label_note/needs_discussion`，且没有在 test3 上调规则？
