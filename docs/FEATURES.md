# 当前上线功能清单

<!-- harness-current-release -->

| 当前上线功能和用户入口 | 发布开关 | 验证测试和可视化交付 |
| --- | --- | --- |

当前尚无关联这套开关和验收证据的部署回执。Windows 安装包的版本见[GitHub Releases](https://github.com/leocql5184-dev/ReadMaster/releases)。

## 源码中已启用、等待部署回执的功能

- **双语阅读**（`bilingual-reader`） · 文献库 → 打开文献 → 点击译文核对原句
- **本地模型诊断**（`model-diagnostics`） · launcher.py --check-models REPORT_JSON
- **模型连接设置**（`model-profiles`） · Models → 保存连接设置
- **文献库**（`paper-library`） · 导入 PDF、查看文献库并管理本地文献
- **翻译任务**（`paper-translation`） · 阅读器 → 开始翻译或暂停
- **译文 PDF 导出**（`pdf-export`） · 生成译文 PDF、下载已生成的单语或双语文件

登记开发和退役功能、复跑开关两态的方法见[功能登记](../tools/feature-catalog.json)。

复跑单项时，在项目根执行以下命令，将 ID、版本、目标替换为本项目值。

```shell
python tools/verify_behavior.py capture --feature ID --version VERSION --target TARGET --out .harnessess/evidence
```
