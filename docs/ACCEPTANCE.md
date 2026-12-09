# 从决定到回归测试

## 什么时候追问

立项时核对使用者、范围和成功场景。已有项目先读现行规格、设计决定、代码及测试。用户点名 Grill Me，或草案中出现会改变验收或兼容承诺的歧义时，按 Matt Pocock 的 [grill-me 原版入口](references/matt-pocock/grill-me.md) 调用 `grilling`。当前环境无法调用该技能时，直接读取并执行项目内的 [grilling 原版指令](references/matt-pocock/grilling.md)。已有决定直接引用。实现中若必须改变承诺，重新确认该项。已明确的修复直接进入复现。

这两份文件随项目离线分发，保留上游原文。[固定上游版本](https://github.com/mattpocock/skills/tree/9169c92c5e536f285f006f878095963b4afc675e/skills/productivity) · [MIT 许可](references/matt-pocock/LICENSE.txt)

## 规格中的长期场景

容易把“分析方案”理解成“立即实施”时，先复述本轮要交付什么、获准做什么，再按已明确的范围行动。用户只要求预览时交付只读结果；后续明确同意实施就接着执行。仅在不同解释会改变验收或授权时追问。

在 `docs/product-specs/` 的权威规格里记录决定来源和可观察行为，在同一页用语言标记为 `harness-acceptance` 的 Markdown 围栏存放 JSON 数组。每个场景的 ID 在项目中唯一并保持稳定。依据写用户确认的要求或项目已采用的规范条款，正文链接原始材料。取代旧规则时更新原条目、写明原因，并链接相关计划或设计决定。

下面的 JSON 示范一个命令行导入项目的两种行为，使用时替换成实际测试。围栏仅使用 JSON 时作展示，标为 `harness-acceptance` 后检查器才执行其中的命令。

```json
[
  {"id":"retry-once","kind":"change","basis":"导入规格第 2 条：重试复用任务","expect":"同一任务重试只写一份","test":"tests/test_import.py","command":["python","tests/test_import.py","ImportTest.test_retry"],"old_failure":"expected one import"},
  {"id":"new-task","kind":"preserve","basis":"导入规格第 1 条：新任务独立","expect":"同一文件可在新任务导入","test":"tests/test_import.py","command":["python","tests/test_import.py","ImportTest.test_new_task"]}
]
```

每次行为变更考虑 change 和 preserve 两面。尚无旧行为的全新入口、只保行为的重构可在规格中说明适用范围。可复现 bug 先用独立的预期值通过真实入口重现，再修复；保留测试并纳入日常 CI。人工场景使用 `id/kind/basis/expect/manual/gap`，在 manual 写可重复的操作和预期，在 gap 写当前局限，并在质量记录附实际观察和日期。

## 运行和交接

### 登记核心功能的用户入口

若现有场景的 `command` 已通过正式入口操作并断言结果，`entry` 只需填写 `via` 和 `output_line`，运行器会复用原命令。

在同一场景增加 `entry`。例如某个报表项目的导出场景原有函数回归测试，真实用户还要能从命令行导出一行已知数据：

```json
{
  "id": "export-example", "kind": "preserve",
  "basis": "报表规格要求支持从命令行导出", "expect": "导出示例订单，首行是 order-17,42",
  "test": "tests/test_export.py", "command": ["python", "tests/test_export.py"],
  "entry": {
    "via": "用户在项目根目录执行 reports export",
    "command": ["python", "-m", "reports", "export", "--sample"],
    "output_line": "order-17,42"
  }
}
```

为每条关键用户旅程选实际调用点，直接操作 CLI、公开 API、界面或库的公共接口。遇到 HTTP、界面或文件结果，可复用项目的端到端测试驱动；在核对状态码和响应内容、页面状态或文件内容后才向标准输出打印预定的一行。入口命令须成功退出，输出必须包含完全一致的独立行。采用可重复的测试数据和隔离环境。若原 `command` 已走真实入口，两处可以登记相同命令，日常验收只执行一次。用于历史对照的新测试驱动或样例列入 `test` 或 `fixtures`；真实产品实现从被验证版本读取。

只能人工验收时，在已有 `manual/gap` 场景中写 `"entry":{"via":"报表页面 → 导出按钮"}`，记录操作与实际观察。运行报告分别计数自动和人工入口。新模板启用 `"require_entry":true`，进入 active 的项目至少登记一条核心旅程。已有定制套件保留原配置，暂未登记时报告 `ENTRY GAP`；升级时补入核心旅程并启用该设置。立项阶段仍可记录 planning。巡检时按关键功能逐项核对；入口数量本身不代表覆盖了全部功能。

在仓库根目录运行。项目采用的运行时、环境变量、依赖安装和服务准备步骤写入质量记录，并配置到项目 CI。

| 命令 | 用途 |
| --- | --- |
| `python tools/verify_behavior.py list` | 列出权威规格、依据、预期、用户入口、验证命令和预期输出，标明未登记入口的场景。 |
| `python tools/verify_behavior.py run` | 运行常规套件及各项自动验收，任一命令失败即失败。人工项单列。 |
| `python tools/verify_behavior.py compare --base <提交> <场景ID> ...` | 对本轮变更做基线比较。change 须按 old_failure 的特征失败后转绿；preserve 须两端都绿。 |
| `python tools/verify_behavior.py review --base <提交>` | 撤销已登记保护时要求按本次范围确认；其他测试变化给出复核提示。添加 `--strict` 可阻断所有复核信号。 |

在 `tools/harness-suite.json` 中填入项目已有的完整测试入口，例如 `{"stage":"active","require_entry":true,"commands":[["python","-m","unittest","discover","-s","tests"]],"reason":""}`。选择能实际发现并运行用例的命令。无实现的立项阶段可用 `planning`，留下具体原因及空 commands；输出明确标示尚无运行证据。初始 `pending` 会令行为检查失败。运行命令使用参数数组，shell 管道可放进受版本管理的项目脚本。

compare 会从本地 Git 提交创建临时副本，把当前条目的 test 和可选 fixtures 数组中的测试辅助文件放进基线，然后分别执行同一条目标测试。fixtures 只列测试输入和辅助代码。old_failure 填能区分该故障的一整行实际诊断，Python AssertionError 可只填消息正文。每个命令只验证所选目标，避免其他用例干扰基线结果。依赖安装、找不到测试等错误应当单独修复。需要特殊环境时可在项目原有隔离环境手工执行相同对照并记录输出。没有可复现历史基线时如实记录。

## 独立复核

如果依赖装在工作树内（例如 Node 项目的 node_modules），在 `tools/harness-suite.json` 里配置 `"baseline_setup":[["npm","ci"]]` 或本项目的等效命令。检查器会在临时检出的旧版运行这些命令，再放入目标测试；当前版本沿用项目 CI 的环境。准备失败会报告环境错误。

准备实施前先按下方交付流程识别高影响工作。完成后再核对代码和测试。

对跨模块、旧数据、公共接口或取代历史承诺的变更，以及 review 报出的删测、跳过、断言变更等信号，交给独立复核者查看原始需求、旧规格、实际 diff 和执行结果。还要检查快照是否盲目更新、预期值是否复制实现以及断言变弱等需要判断的情况。在已有计划、质量页或 PR 记录具体文件、复核人、依据与处置。缺少独立复核时保留待审状态。日常 CI 的差异报告提供线索；严格模式适合由项目选择设为强制检查。后续 CI 持续运行现行场景，历史对照留在引入变更的那一轮。

## 每次 bugfix 的交付记录

在 `docs/exec-plans/changes/` 新建一个以工作项命名的 JSON 文件，例如 `retry.json`。长期场景留在产品规格，此处仅引用 ID。一条已有的测试可以保护多次修复。

```json
{
  "work_item": "owner/repo#17",
  "type": "bugfix",
  "change": ["retry-once"],
  "preserve": ["new-task"]
}
```

开工时用 `git rev-parse HEAD` 记下有缺陷的版本，将完整提交号加入记录的 `base`。它使一次修复分多次推送时仍能重放最初的故障。运行 `python tools/check_delivery.py verify docs/exec-plans/changes/retry.json --base <修复前提交>`。通常采用记录所固定的基线；PR 中若该提交已经属于目标分支历史，就按目标分支当前基线验证，避免把已合并的修复再次算成本次修复。每个自动 change 须在旧版出现指定诊断、修复版通过，每个自动 preserve 须两端通过。复用旧场景时可在本次记录用 `"old_failure":{"retry-once":"expected one import"}` 指定本次故障。只有一个全新版本可用时，填具体 `baseline_gap`，结果单列为 CURRENT ONLY。

人工场景在规格中写 `manual` 与 `gap`，在本次记录添加实际观察，例如 `"manual_evidence":{"large-label":{"file":"docs/QUALITY_SCORE.md","quote":"2026-12-07 真机 A，字号 200%，所有按钮名完整显示。"}}`。quote 必须与文件中的一整行相符。交付时列出步骤、观察和仍需依赖的环境。人工项不计入自动回归覆盖。

## 高影响工作的开工确认

数据迁移、公共 API 兼容变化、权限边界变化、取代旧承诺分别写为 `data-migration`、`public-api`、`permissions`、`prior-promise`。行为增强可使用 `"type":"change"`，同时是修复时继续用 `bugfix`。在同一记录增补如下字段。引用仓库文档的一整行原文；来源是对话或 issue 时，在仓库保留必要摘录与原始出处。

```json
{
  "risks": ["public-api"],
  "decisions": [{
    "decision": "重试复用任务，显式新建导入仍会创建任务。",
    "file": "docs/product-specs/import.md",
    "quote": "同一个任务重试只写一份；用户显式新建的任务独立导入。",
    "covers": ["retry-once", "new-task"]
  }]
}
```

1. 填好产品规格中的实际例子与观察方法，运行 `python tools/check_delivery.py preview <记录路径>`，测试文件可以稍后实现。只适用 change 或 preserve 时，在 `scope_note` 解释原因。
2. 给决策人看一张简短的清单。列出来源、具体改变、需保护的结果和验证方法，附预览编号。对方可以回复“确认”或“同意按清单实施”，这时把展示过的 `Scope ID: <编号>` 和实际答复按相邻两行摘录。也支持直接回复 `确认 <编号>` 或 `Approve <编号>`。对方可以纠正其中一项，更新规格、重出清单后再确认。避免向用户展示原始 JSON。
3. 把实际答复原文摘录到独立的来源文档；在记录里填 `confirmation` 对象，包含 `by`、`reference`（原对话、会议记录或 issue 评论位置）、`file` 和 `quote`（确认原文）。有同范围的已确认记录即可复用。运行 `python tools/check_delivery.py plan <记录路径>`，通过后开始实现。在交付时用 `verify` 复核。验收预期、方法、决定或保护边界变化会使旧编号失效。原始出处供人复核，脚本检查引文和范围一致性。

## CI 如何识别本次工作

- push 与 PR 会检查本次新增或更新的交付记录。日常完整测试继续运行所有现行自动场景。已合并的旧修复只在显式重放时再做历史对照。
- PR 或它会关闭的 issue 使用 `bugfix`、`high-impact` 标签。每个带标签的关联 issue 均须有对应记录，`work_item` 写成 `owner/repo#编号`。带标签的 PR 可引用自身或它会关闭的 issue，也可在 PR 正文独立一行写 `Harness-Delivery: docs/exec-plans/changes/retry.json`。缺失或错配会令检查失败。只有 issue 标签变化时，在 PR 上重新运行作业以读取新值。
- 非 GitHub CI 或本地运行 `python tools/check_delivery.py ci --base <提交> --require bugfix`，高影响工作可同时指定 `--require high-impact`。GitHub 作业用只读元数据识别标签；行为检查本身使用本地 Git、Python 与项目测试。要求合并前必须通过时，把相应作业设为仓库的必需状态检查。

## 确认撤销已有保护

撤销或替换已登记的用户入口及其观察条件也进入本节的范围确认。测试文件等价迁移时可保留原保护。涉及高影响工作的范围预览会展示入口及预期输出。

默认的差异审查会列出被删除的验收 ID、从自动降为人工的场景、被撤掉或替换的测试与夹具，以及改用其他命令的已登记场景。每个关联场景继续用相同命令运行同一内容、仅调整文件路径时可以直接通过。普通断言改写等线索保留在审查输出。

需要有意撤销时，先把列出的变更、原因和替代保障给有决策权的人核对。命令会输出本次 Git 基线与撤销范围对应的编号。GitHub 项目在本仓库的 issue 或 PR 里，由 owner、member 或 collaborator 的个人账号单独发布完整的 `Approve protection change <编号>` 评论。在 `docs/exec-plans/protection-approvals/<编号>.json` 写入 `{"comment": 12345}`，数字取自评论链接的 `#issuecomment-12345`。CI 会通过只读 API 读取原评论，核对身份类型、仓库关系和原文。更新文件后重跑检查。使用 `review --base <提交> --github-repo OWNER/REPO` 可以在本地重演。

其他平台可由受信任的 CI 或人工验收者提供仓库外的 JSON 文件，含 `by`、`reference` 和逐字确认的 `quote`，用 `review --base <提交> --approval-file <外部文件>` 检查。此方式由提供方负责核实人的身份和原始出处。基线或撤销范围变化后重新核对编号。其余测试和交付检查仍须通过。
