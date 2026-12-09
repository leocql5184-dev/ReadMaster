# 测试与验收记录

## 在 Windows 上复现

从仓库根目录使用 Python 3.12 虚拟环境，按[开发运行说明](../README.md#使用与运行)安装依赖。浏览器回归需要 Node.js、Playwright 和 Microsoft Edge。可以在本地安装 Playwright，或用 `READMASTER_PLAYWRIGHT` 指向现有的 Playwright 包。

```powershell
.venv\Scripts\python.exe tools/verify_behavior.py run
```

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
