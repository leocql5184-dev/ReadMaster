# 测试与验收记录

## 在 Windows 上复现

从仓库根目录使用 Python 3.12 虚拟环境，按[开发运行说明](../README.md#使用与运行)安装依赖。浏览器回归需要 Node.js、Playwright 和 Microsoft Edge。可以在本地安装 Playwright，或用 `READMASTER_PLAYWRIGHT` 指向现有的 Playwright 包。

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt Pillow
npm ci
.venv\Scripts\python.exe -X utf8 tools/check_harness.py --public --ready
.venv\Scripts\python.exe tools/verify_behavior.py run
```

六项源码功能各运行一次开启态和关闭态。探针使用临时文献库、合成 PDF 和本机服务。双语阅读从 Edge 文献库实际打开论文，录下中文、英文和恢复译文的画面。其他探针记录导入去重、模型配置读写、翻译任务调度与暂停、导出前置条件与文件下载、模型诊断命令的实际结果。[功能登记](../tools/feature-catalog.json) · [双态探针](../tests/feature_probe.py)

运行后可打开 `.harnessess/evidence/bundle.json`，按功能摘要找到终端图和阅读录屏。GitHub Actions 的同名证据在 `harnessess-feature-evidence` 制品中。翻译调度探针隔离外部模型调用，导出探针使用预生成的合成文件。整篇译文质量和新安装包需要另行验收。[部署与回执](RELEASES.md)

套件会执行 Python 单元与集成测试、Node 字数统计，以及三个无头 Edge 场景。生成式 PDF 用例自行建立临时文献库，检查导入后能读回原文件，以及同一文件改名后仍能复用。

真实论文回归另需测试夹具。八个 HTTP 用例使用一份固定的 33 页文献，驱动会将其复制到隔离文献库。可通过 `READMASTER_HTTP_FIXTURE` 指定同时包含 `original.pdf` 和 `document.json` 的夹具目录。版式样本测试还读取本地准备的 `tests/paper_sets/`。在公开源码检出中，缺少相应夹具时测试会报告跳过。[HTTP 驱动](../scripts/verify_reader_http.py) · [版式样本检查](../tests/test_pdf.py)

## 2026-12-09 完整环境实测

| 项目 | 观察结果 |
| --- | --- |
| Python 与本机 HTTP | 在具备测试夹具的工作区运行 181 项测试，全部通过，零跳过。 |
| 阅读器交互 | 三组 Edge 场景通过，覆盖句块中英切换、搜索与跨页定位、复制菜单和暂停恢复。字数统计用例通过。 |
| 本地模型推理 | 6 个 COMETKiwi 样本和 1 个 XCOMET 样本的得分均与保存的基准一致。XCOMET 错误区间和缓存命中检查通过。 |
| 空闲进程回收 | 确定性用例在修复前复现了超时，修复后进程读到 EOF 并退出。进程复用与退出用例各连续通过 15 次。 |

这一轮验证覆盖本地推理和阅读器控制流程。整篇论文在外部翻译服务上的译文质量，以及全新 Windows 系统的安装、升级和卸载，仍需在相应环境中验证。[产品验收场景](product-specs/new-user-onboarding.md) · [进程回归](../tests/test_comet_service.py) · [双模型推理脚本](../scripts/verify_kiwi_backend.py)
