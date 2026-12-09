# ReadMaster 架构地图

<!-- harness-status: grounded -->

在 Windows 上用项目虚拟环境运行 `.venv\Scripts\python.exe launcher.py`。WebView2 显示本机服务提供的阅读器。启动参数、模型资源和首次运行步骤见 [README](README.md)。

| 用户操作 | 执行路径 | 可观察的结果 |
| --- | --- | --- |
| 导入带文字层的 PDF | [本机 HTTP 服务](readmaster/server.py) → [版式提取](readmaster/pdf.py) | 保存原文件、页面和有固定编号的句块。相同文件再次导入时复用文献。 |
| 开始翻译 | 服务调度 → [分批处理](readmaster/translation_schedule.py) → [BabelDOC 适配](readmaster/babeldoc_agent.py) → [模型通道](readmaster/agents.py) | 按批保存译文，阅读页面随进度更新。 |
| 审校译文 | [全文质量控制](readmaster/quality.py) → [本地评分进程](readmaster/comet_service.py) 与评估、修订和验收角色 | 保留评分、问题及需要复核的状态。 |
| 阅读与查找 | [页面](web/index.html) → [阅读器交互](web/app.js) → 本机文献接口 | 原位切换句块，查找定位到相应页面。 |

BabelDOC 重排与 COMET 评分分别使用独立运行环境。打包从 [客户端脚本](scripts/package.py) 和 [安装包脚本](scripts/build_installer.py) 进入。翻译引擎和评分管线的接入记录分别见 [BabelDOC](BabelDOC接入记录.md) 和 [COMET](COMET评估接入.md)。

依据：[桌面启动器](launcher.py)、[桌面生命周期](readmaster/desktop.py)及上表链接的实现。
