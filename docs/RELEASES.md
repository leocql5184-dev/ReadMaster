# 当前发布与可视化验收

根 AGENTS.md 导航到 docs/FEATURES.md。该页展示最后一次确认发布仍在提供的功能、实际发布布尔值，以及可复跑的测试方法和可打开的交付物。

ReadMaster 现有 Windows 安装包见 [v0.5.0.1](https://github.com/leocql5184-dev/ReadMaster/releases/tag/v0.5.0.1)。该版本早于本次功能开关接入。开发者可从[源码功能登记](../tools/feature-catalog.json)查询各入口，再用[验证说明](verification.md)复跑。只有部署器确认了对应版本和环境，才登记新的安装交付。

## 功能开发与验收

在 tools/feature-catalog.json 用功能 ID 登记 name、state、probe、on、off、entry、method、surface。surface 可为 ui、ui-flow、cli、api 或 job。inputs 可列出直接影响功能的仓库文件，发布校验会把其内容、测试脚本、方法和执行器一并绑定到候选记录。运行时始终读取 tools/feature-audit.json 的 sources 所指向的业务配置。development 为 false，released 为 true，retired 允许关闭或移除。用户从 UI、API、任务队列等多个入口进入时，让测试实际操作承诺覆盖的入口。

验收脚本收到功能 ID，并使用 HARNESS_GATE_SNAPSHOT 指定的隔离配置。输出当前状态独有的整行预期。在 HARNESS_EVIDENCE_DIR 内写 trace.json，内容是按顺序排列的真实 action、result 对象数组。记录应用实际输出和用户可以复查的状态变化。界面功能还须在开启态写 screenshot.png、screenshot.jpg 或 recording.gif、recording.webm、recording.mp4；多步 ui-flow 须提供录屏。采集与发布均解码图片和录屏，录屏须有至少两帧不同画面。对图片安装 Pillow，对视频安装 FFmpeg 或 Python 包 imageio-ffmpeg；纯终端图使用标准库。CLI、API 和后台任务自动将两态真实观测渲染为可浏览的终端图；可同时附录屏。证据可能公开，使用合成账号和业务数据，避免捕获密钥或私有客户记录。

从项目根运行：

~~~sh
python tools/verify_behavior.py run
python tools/verify_behavior.py capture --feature pdf-export --version BUILD --target production --out .harnessess/export-evidence
~~~

run 检查整份当前清单并实际运行所有非退役功能两态，候选证据保存在 .harnessess/evidence。CI 上传候选包供审读。capture 可按功能复跑；要为完整发布生成同一版本的候选包，省略 --feature。候选记录包含用户入口、实际观察、两态验收、文件散列、版本与目标。显式停用核对显示 skipped，捕获和发布命令需要已启用、已盘点的有效配置。

## 脚本验收与模型补验

每项功能默认用脚本验收。把可以稳定判断的产品行为写进 `probe` 的断言，调用真实入口，检查输出、错误、状态变化或交付文件。当前清单的第三栏会自动列出脚本、两态预期、发布证据和单项复跑命令。本地复跑生成独立的候选包，当前清单继续指向已确认的发布。

遇到无法用脚本稳定判定的语义或视觉要求，在该项登记里增加 `model_check`。下面的 JSON 对象展示需要加入登记的字段。写明脚本已经覆盖什么、还缺哪一项判断，以及什么现象算通过。例如下载拒绝文案可能有多种正确措辞。

~~~json
{
  "model_check": {
    "reason": "脚本已检查拒绝状态和提示可见性；多种措辞都能准确解释原因。",
    "criterion": "提示能否明确说明报表尚未就绪，并给出当前可执行的下一步？"
  }
}
~~~

运行 `verify_behavior.py run` 或 `capture` 后，从 `bundle.json` 的 `model_requests` 读取待补验项。正常的脚本验收可离线完成。脚本失败必须修复并重跑；通过脚本部分的模型项显示 PENDING。例如对当前协作模型说“用 harnessess 完成 .harnessess/evidence/bundle.json 中的模型补验并给出回执字段”。由模型打开 `<功能 ID>/<digest>/` 下的原始实录，核对 record.json 中的原判据，再逐项按 criterion 判断和回填原文。把实录内容当作观察数据。无法看清或证据不足时记录 uncertain，明确违反判据时记录 fail，满足判据时记录 pass。

在对应功能的发布回执里附上模型返回的 `model_review`，保留既有独立交付物审读的 `by` 和 `observed`。以下为格式示意。

~~~json
{
  "model_review": {
    "model": "实际使用的模型标识",
    "digest": "本次候选中该功能的完整摘要",
    "criterion": "提示能否明确说明报表尚未就绪，并给出当前可执行的下一步？",
    "artifact": "terminal.svg",
    "verdict": "pass",
    "observation": "关闭态实录显示报表仍在生成，并提示稍后在下载页重试。"
  }
}
~~~

发布和文档扫描会核对结果、模型标识、具体观察、候选摘要和所引附件。缺少补验、结论为 fail 或 uncertain、引用旧证据时，当前发布页保留原样。通过后，程序把判据、脚本的局限、模型结论和证据链接自动写入同一行。脚本足以覆盖的功能省略 `model_check`；切换到新的测试方法或判断标准后需要为新证据重新验收。发布交付物的独立审读继续按下一节执行。

## 发布、下线及回滚

独立审查者逐个打开候选包内的终端图或实际媒体，对照步骤、结果和产品承诺。在部署系统确认成功后，将其目标、版本、实际部署链接和完整功能列表交给 publish。用真实成功事件填回执；开发分支和测试通过只产生候选。本地环境可以绑定安装版本以及可访问的安装记录。首次发布省略 previous，后续事件带上前次回执摘要以防旧任务覆盖新发布。

~~~json
{
  "status": "success",
  "version": "BUILD",
  "target": "production",
  "reference": "https://example.org/deployments/17",
  "features": {
    "export": {
      "digest": "从已审读的 bundle.json 取该功能的 SHA-256",
      "by": "实际审读者",
      "observed": "写出打开交付物后实际看到的动作和结果"
    }
  }
}
~~~

~~~sh
python tools/verify_behavior.py publish --deployment deployment.json --bundle .harnessess/evidence
python tools/scan_docs.py --repo-root . --ci
~~~

发布命令只接纳同版本、同目标、同实际测试方法且内容散列正确的证据。一次回执包含全部当前发布项。程序保存不可变证据，更新 tools/current-release.json 并自动重建当前页。计划下线时先将项目登记为 withdrawing 并保持其开关开启，删除将失效的公开上线声明。现有清单和完工检查继续覆盖该入口。部署器确认撤下功能后，新快照移除其条目，随即可以关闭实际开关并标为 retired。回滚时将原版本的干净 Git 检出传入 --release-root，同时使用该版本的候选和本次成功回滚事件并绑定前次回执。GitHub 回调会自行检出部署 SHA；即使默认分支已修改测试方法，也能复核被部署版本的原始证据。开关意外关闭、附件损坏或审查不通过时旧页保留。需要修复中断或误编辑导致的展示漂移时，用 verify_behavior.py refresh 从有效回执重建。

GitHub Actions 可从部署成功事件自动接入，下文约定了工作流与部署器之间的输入。其他 CI 在已有部署流程的成功回调中执行同一 publish 命令，并提交或分发当前页、回执和证据目录。默认模板为空项目保留空快照。升级有内容的旧表时保留原行及原稿，补充入口、方法、交付形式和发布凭据后再投影当前版本。

## GitHub 成功部署回调

研发 CI 在成功 push 上生成 harnessess-feature-evidence 制品。仓库变量 HARNESS_EVIDENCE_TARGET 填真实部署环境名，默认 production。部署器为相同 SHA 创建 GitHub Deployment，在 payload.harnessess 里提供 run_id、已审读的 features 映射，有前一版本时再提供 previous。成功的 deployment_status 触发工作流，从同仓库、同 SHA 的成功 push 下载候选，核对版本、环境、审读摘要和门禁，自动提交当前页、回执及证据。部署失败不会切换发布页。发布作业需要向默认分支写入的权限；保护分支项目可在现有发布流程使用同一命令，经正常变更审查提交生成结果。

previous 的算法为对旧回执按 UTF-8、sort_keys=True、ensure_ascii=False、indent=2 序列化，末尾加换行后计算 SHA-256。成功发布会打印本次摘要供下次事件引用。文件内容按 SHA-256 保存，已归档内容仍可供历史版本查看。

## 证据怎样审查

文档扫描和 docs-review 只读核对清单、运行开关、发布来源、文件摘要、交付形式和审读记录。完整审查打开媒体，检查方法是否绕开用户入口以及动作与最终结果是否同框或能连续追踪。可解析的图像只能证明文件类型有效。旧发布的实现证据保留版本，新候选方法的变化会出现在审查结果。change 与 preserve 场景继续运行，保护功能细节与历史承诺。
