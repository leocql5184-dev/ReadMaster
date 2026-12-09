# 从导入论文到核对原句

<!-- harness-status: grounded -->

1. 在 Windows x64 启动客户端。首次打开可配置模型，也可以先进入阅读器。PDF 解析和打开已保存文献均可独立验证。
2. 导入带文字层的英文 PDF。文献库应保留原文件并提取页面和句块。改名后再次导入应复用同一篇文献。
3. 使用已配置的通道启动翻译。已保存的译文可阅读，点击句块可核对英文。搜索可在同一页或不同页之间定位命中。
4. 全文质量流程要求至少 97% 的评估单元得分严格大于 0.7，全部单元至少为 0.5。语义审校和独立验收均须处理实质错误。界面显示初译完成时，后台仍可能处于复核阶段。

HTTP 用例使用生成的 PDF 和临时文献库。浏览器用例运行真实页面代码，并注入可重复的文献数据。复现命令见[测试与验收记录](../verification.md)。

```harness-acceptance
[
  {
    "id": "import-pdf",
    "kind": "preserve",
    "basis": "文件内容哈希用于文献去重，原 PDF 与句块可回读。",
    "expect": "首次导入保存原文件并提取正文，同一文件改名后返回相同文献。",
    "test": "tests/test_http.py",
    "command": [
      "python",
      "-m",
      "unittest",
      "discover",
      "-s",
      "tests",
      "-p",
      "test_http.py",
      "-k",
      "test_import_and_reopen_by_content"
    ],
    "entry": {
      "via": "阅读器导入按钮调用 /api/import，再通过文献接口打开",
      "output_line": "PASS: PDF import preserves the original and a renamed copy reuses the document"
    }
  },
  {
    "id": "toggle-sentence",
    "kind": "preserve",
    "basis": "阅读页面允许直接核对指定句块的英文。",
    "expect": "点击正在显示中文的句块切换为对应原句，再次点击恢复原译。",
    "test": "tests/search-browser.cjs",
    "command": [
      "node",
      "tests/search-browser.cjs"
    ],
    "entry": {
      "via": "阅读页 → 点击已翻译句块",
      "output_line": "PASS: clicking a translated sentence reveals its source and restores the translation"
    }
  },
  {
    "id": "find-text",
    "kind": "preserve",
    "basis": "查找命中应定位到对应页面和文本。",
    "expect": "中英文查找均可定位，同页和跨页跳转都滚动到命中处，关闭查找恢复译文。",
    "test": "tests/search-browser.cjs",
    "command": [
      "node",
      "tests/search-browser.cjs"
    ],
    "entry": {
      "via": "阅读页 → 查找 → 上一个或下一个",
      "output_line": "{\"wordHighlight\":true,\"samePageJump\":true,\"crossPageJump\":true,\"nativeWordBounds\":true,\"clearRestoresTranslation\":true,\"errors\":[]}"
    }
  },
  {
    "id": "live-paper-review",
    "kind": "preserve",
    "basis": "项目首页的全文质量验收标准。",
    "expect": "评分达标并通过语义审校与独立验收后记录通过，存在阻塞错误时进入修订或待复核状态。",
    "manual": "在配备两个评分模型和已授权翻译通道的客户端导入可发送的测试论文，启动翻译，核对终态、评分分布和验收记录，并抽查译文与原句。",
    "gap": "日常套件使用测试替身验证阈值、修订与状态逻辑。真实模型输出和论文翻译质量需要独立实测。",
    "entry": {
      "via": "阅读器 → Models → 配置通道 → 打开 PDF → 开始处理"
    }
  },
  {
    "id": "comet-idle-release",
    "kind": "change",
    "basis": "COMET 常驻进程在连续评分时复用模型，空闲时释放内存。",
    "expect": "空闲计时器触发后，评分进程读到 EOF 并退出。",
    "test": "tests/test_comet_service.py",
    "command": [
      "python",
      "-m",
      "unittest",
      "discover",
      "-s",
      "tests",
      "-p",
      "test_comet_service.py",
      "-k",
      "test_idle_timer"
    ],
    "old_failure": "idle worker never stopped"
  },
  {
    "id": "comet-worker-cancel",
    "kind": "preserve",
    "basis": "暂停评分应中断当前计算，释放服务占用的进程。",
    "expect": "评分期间取消请求会触发中断并清理服务中的进程引用。",
    "test": "tests/test_comet_service.py",
    "command": [
      "python",
      "-m",
      "unittest",
      "discover",
      "-s",
      "tests",
      "-p",
      "test_comet_service.py",
      "-k",
      "test_cancellation_kills_inflight_worker"
    ]
  }
]
```

依据：[项目首页](../../README.md)、[评分门槛](../../readmaster/quality.py)、[首次使用测试](../../tests/test_models.py)。
