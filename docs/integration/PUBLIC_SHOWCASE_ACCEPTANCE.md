# 公开演示交付验收记录

开发基线：origin/main `97d1a64`。功能分支：`feat/public-showcase-pages`。隔离工作区：`.showcase-pages`。原工作区改动保留。

## 本地已执行

- npm ci：通过；npm audit：0 vulnerabilities。
- 全部现有前端 node:test 与新增样本边界测试：17/17 通过。
- 默认 build 与 `/AquaGuard-Edge/` base build：通过，保留 index.html、c.html、showcase.html。
- Showcase Playwright：四场景、35/40 秒窗口切换、指标来源、模拟确认不改变物理状态、重复点击禁用、场景/窗口/刷新重置、train/all 分区切换、390px 布局、控制台和请求检查通过。
- 既有 browser-acceptance、analytics-acceptance、shell-acceptance、trends-acceptance、evidence-acceptance、visual-review、workbench-screenshots：全部退出码 0。使用本次独立 simulation 服务和数据库，测试后关闭该服务；随机本地凭据只在进程环境中，不进入源码或发布产物。
- `browser-recovery.cjs` 需要外部 MQTT 停报、重启与新 boot 调度，不属于本次纯静态演示的服务前提，未执行；不得将上述通过结果描述为真实 MQTT 恢复验收。
- 页面截图：四场景桌面、四场景 390px、模拟确认后，共 9 张。已人工查看移动长截图，增大曲线标注并增加表格横向滑动提示。
- git diff --check：通过。公开输入的 PAT、AWS key、私钥和长凭据赋值模式检查无命中；精选数据人工核对为历史公开仿真记录。

本机 Playwright 使用已安装的 Google Chrome；Actions 使用 Playwright 配套 Chromium，以 CI 结果作为发布门禁。先前预览 base 不一致导致的资源 404 已通过为 preview 明确传入相同 base 修复，没有通过忽略错误或伪造 API 响应绕过验收。

## 交付位置

- 页面与适配：web/showcase.html、web/src/showcase-*。
- 数据：直接引用 spikes/SP-04/evidence/r07 的冻结报告与场景清单。
- 测试：web/tests/showcase-data.test.js、web/tests/showcase.spec.js。
- 发布：.github/workflows/public-showcase.yml。
- 手册与限制：docs/integration/PUBLIC_SHOWCASE_PAGES.md。
- 本地截图与报告：web/test-results、web/playwright-report；既有回归结果：.local/frontend-regression/summary.json。
- Actions 截图与报告：对应成功运行的 showcase-browser-evidence artifact，保留 30 天。

## 已完成的线上验收

- 首次发布提交：`e11a85f`；[Actions 构建与发布记录](https://github.com/ICEXUAN-2707/AquaGuard-Edge/actions/runs/46261326218)，build/deploy 均 success。
- [公开演示](https://icexuan-2707.github.io/AquaGuard-Edge/showcase.html) 已可访问。
- 对真实线上 URL 执行相同 Playwright 验收：1 passed（17.0 秒）；覆盖四场景、模拟确认、评估分区、刷新、390px、控制台与请求隔离。线上截图位于本地 web/test-results，首发 CI 截图在上述运行的 artifact。
- 完善交付记录时仅整理 Playwright 配置、增加 60 秒测试上限，不改网页产物；后续发布记录以分支最新成功 Actions 为准。
