# 公开交互演示开发、验收与部署

## 范围

入口：`web/showcase.html`。预期网址：https://ICEXUAN-2707.github.io/AquaGuard-Edge/showcase.html 。原有 index.html、c.html 保持构建，原业务逻辑不变；静态托管不提供它们需要的业务后端。

新增仅 React 入口、样式、纯函数数据适配、Playwright 测试和一个 Workflow。复用现有 `Evaluation` 和 `c-display`、`c.css`、`c-evidence.css`，不引入后端、路由、全局状态库或图表库。

## 数据来源

直接静态导入固定基线 `97d1a64` 中的 `spikes/SP-04/evidence/r07/report.json` 与 `scenarios_v1.json`。不复制或手工改写指标。构建时计算报告 SHA256，页面显示摘要并支持导出，证据链接固定提交。

四种回放分别为 eval 分区：attended-eval-2218、left_10-eval-2303、attended_wet-eval-2235、presence_stop-eval-2354。每个展示 30/35/40/45 秒窗尾，共 16 个窗口。曲线使用报告的窗口流量均值、人员窗尾状态、水接触窗口特征，不伪装成原始采样；未知断线。

完整算法对照保留原报告的 34 个 trial、17 个场景族、136 个窗口及失败/拒判/不可区分记录。评估集 17 个 trial 中仅 10 个可判定，不能把全部 17 个作为二分类分母；C3 是影子推断，没有证明优于 C2 或生产有效。

“风险与模拟确认”是窗口风险的展示交互，不是伪造的业务事件。确认仅修改内存的 acknowledged，场景/窗口切换及刷新重置，不改变物理信号，不关闭业务事件，不发 API、通知、MQTT 或云回执。

云证据链接为 `C22_PROTOCOL_EVIDENCE.md`，该记录明确无 IoTDA 真实连接。本页只证明对应协议核对，不声称当前云在线或联系人收到。

## 本地验证

使用支持当前 Vite 的 Node 24；从仓库根目录进入 web：

```powershell
npm ci
npm test
npm run build
npm run build -- --base=/AquaGuard-Edge/
npx playwright install chromium
npm run test:showcase
```

Playwright 自动启动 4173 preview，验证实际 Pages 子路径产物、四场景、来源、拒判、确认隔离、评估分区、刷新、390px 无页面横向溢出、无 pageerror/console.error/失败请求/HTTP 错误/业务 API 或 WebSocket。截图及失败 trace 在 `web/test-results`，HTML 报告在 `web/playwright-report`。它们不进入源码 Git。线上复核使用同一测试：

```powershell
$env:SHOWCASE_URL='https://ICEXUAN-2707.github.io/AquaGuard-Edge/'
npm run test:showcase
Remove-Item Env:SHOWCASE_URL
```

现有 node:test 测试由 npm test 全量执行。原有 CJS 业务浏览器验收需要其指定的本地服务、运行凭据及仿真时序，不能用静态 Showcase 的测试结果代替；具体执行情况记录于交付验收记录。

## 发布

本次用户明确授权部署；开发隔离在 `feat/public-showcase-pages`，不直接覆盖主分支。首次部署由此功能分支的受限 push 触发 Workflow；只有该分支指定路径变更触发，不配置 main 自动部署。后续手动运行需 Workflow 已存在于默认分支；若维护者之后审核合并，可在 Actions 选择 Public Showcase Pages → Run workflow。此限制来自 GitHub 手动触发机制，不额外建设发布系统。

维护者需把 Settings → Pages → Source 设为 GitHub Actions（可通过 Pages API 设置 build_type=workflow），允许 github-pages environment 从该发布分支部署。不要添加设备凭据或 PAT 到工程。Actions 仅使用内置 GITHUB_TOKEN/OIDC，deploy job 具备 pages:write 与 id-token:write。

Workflow 在 Ubuntu/Node24 执行锁文件安装、全部单元测试、两个 base 构建及 Chromium 点击截图验收，成功后只上传 web/dist 到 Pages。失败报告保留 30 天，任何测试失败均不发布。Workflow 运行记录保留实际提交号与部署地址。

发布后访问完整 showcase.html 地址并刷新；项目根 index.html 仍为原有基线入口，不擅自替换。将完整 Showcase 地址用于竞赛材料。

回退：选择已验收的功能分支旧提交，创建新的 revert 提交并验证后推送；不 force-push，不 reset 主分支。GitHub 仅托管一个当前 Pages 站点，后续部署会替换该站点内容。

## 自我审查

- 样本直接来自仓库报告；没有凭空增加性能指标或真实回执。
- 原业务文件仅 vite 配置增加 HTML input、构建报告摘要定义，package 增加必要测试命令和依赖；未改事件状态机。
- 展示复用原评估组件；不用复杂 Adapter 类或虚拟服务。
- 无时间老化误判：只选择报告相对时间窗口，不依赖浏览器当前时钟。
- 不新增 SPA 路由；HTML 实体路径配合 base 保证刷新可访问。
- 全量报告压缩后约几十 KB，避免额外分包平台或数据接口；所有样本原本为公开仿真资产。
- 已知限制：无硬件/云/通知验收，小样本仿真不能证明生产效果。

官方依据：[Vite 静态部署](https://vite.dev/guide/static-deploy)、[GitHub Pages 自定义工作流](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)。
