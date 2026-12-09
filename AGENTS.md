# ReadMaster 开发地图

这份地图供开发者和代理定位规格、实现和回归用例。安装与启动从 [README](README.md) 进入，[文档首页](docs/README.md)列出阅读入口，完整目录见 [docs/](docs/)。

<!-- harnessess:navigation -->
## harnessess 项目导航

| 要改什么 | 先看哪里 | 用什么验证 |
| --- | --- | --- |
| PDF 导入、去重与读档 | [产品规格](docs/product-specs/new-user-onboarding.md)、[本机服务](readmaster/server.py)、[PDF 解析](readmaster/pdf.py) | [HTTP 导入与读档测试](tests/test_http.py) |
| 句块切换、查找与阅读进度 | [阅读器页面](web/index.html)、[页面交互](web/app.js) | [切换与查找](tests/search-browser.cjs)、[进度显示](tests/progress-browser.cjs) |
| 翻译、修订与全文验收 | [架构地图](ARCHITECTURE.md)、[翻译调度](readmaster/translation_schedule.py)、[质量控制](readmaster/quality.py) | [评分门槛](tests/test_quality.py)、[独立验收](tests/test_quality_acceptance.py) |
| COMET 评分进程 | [进程生命周期](readmaster/comet_service.py) | [取消、复用与空闲退出](tests/test_comet_service.py) |
| Windows 打包与发布 | [发行说明](WINDOWS安装与发布.md)、[安装包构建](scripts/build_installer.py) | [安装验证](scripts/verify_installer.py) |
| 功能开关与发布状态 | [上线功能清单](docs/FEATURES.md)、[源码功能登记](tools/feature-catalog.json)、[部署与回执](docs/RELEASES.md) | [双态探针](tests/feature_probe.py)、[行为验收规范](docs/ACCEPTANCE.md) |

## 提交前验证

在 Windows 仓库根目录，使用项目虚拟环境列出验收场景，再运行回归套件。

```powershell
.venv\Scripts\python.exe tools/verify_behavior.py list
.venv\Scripts\python.exe tools/verify_behavior.py run
```

套件覆盖 Python、Node 字数统计和 Edge 阅读交互。交付时说明实际通过、跳过的用例及原因。依赖、论文夹具和测试范围见[验收记录](docs/verification.md)。

保留工作区已有修改。变更可见行为时，同步更新[产品规格](docs/product-specs/new-user-onboarding.md)与对应测试。公开源码通过[导出脚本](scripts/prepare_github_source.py)生成。若检出中包含 `docs/workspace-guide.md`，同时遵循其中的计划、知识库和交付检查约定。
<!-- /harnessess:navigation -->
