# MQTT 延迟分层排查与两轮实验方法总结

## 当前结论与证据等级

**重叠故障的时间语义原因已复现；历史五次 13–19ms 延迟不能事后唯一归因于 broker、网络栈或回调调度。** 本轮新增客户端和 broker 进程内打点、对照及校准，进一步缩小了推断范围，但没有在无延迟注入的短实验中重现这些峰值，不能将新实验的平均值或最大值回填到旧消息。

原一小时 `FAILED`、584 次 200 / 136 次 503 的结论保留。业务算法、B 冻结校验、TTL 和原始时间戳均未修改；没有重跑一小时。新增代码仅用于显式启动的本机诊断。

## 一、历史数据能排查到哪里

原打点的 `publish_start → process_message.started_monotonic` 覆盖发布端排队、socket 调用、broker、网络/内核及接收线程等多层，不能一律称为网络耗时。broker 原始详细日志只有整秒时间戳，缺少毫秒级 IN/OUT；没有内核收包和线程唤醒记录。

五条慢 flow 的上一条消息，其核心入库/ACK 调用已分别在本次发布前约 300、291、283、247、214ms 完成。该证据不支持直接认定“上一条核心 SQLite 操作正在挡住它”。原回调仍有 JSON 日志和 timing 文件 fsync 尾部未单独打点，因此也不能完全排除尾部或其他负载的影响。详见 `historical-five.json`。

## 二、新增分层打点

`scripts/mqtt_transport_probe.py` 在独立子进程中包装已安装 Paho 的排队、socket 读写、消息分派和用户回调边界；调用原 CLI 与存储路径，未编辑这些业务文件。打点先写内存，子进程退出时落盘，避免为每个点新增同步刷盘。

`scripts/mqtt_route_probe.c` 只注册诊断 broker 的 MESSAGE_IN、MESSAGE_OUT 和 TICK 事件，不改载荷或权限；每条记录用 QueryPerformanceCounter，缓冲日志经 TICK 刷出。用现有 gcc 和 broker SDK 构建，只在私有配置中加载，不向安装目录写文件；DLL 不作为交付二进制提交。SDK 的伞形头文件依赖未附带 cJSON，本工具直接包含 broker/plugin 专用头文件，不安装新依赖。

|区间|实际测量含义|不能据此声称|
|---|---|---|
|publish_start → socket.send 开始|发送 API 处理、编码、排队及线程等待|全部是 broker/网络延迟|
|socket.send 返回 → broker IN|发送侧内核、broker 读包/调度/解析至钩子的合并区间|纯 TCP 传输时间|
|broker IN → OUT|钩子之间的内部处理/路由，含探针开销|broker 的全部开销|
|broker OUT → 首次 socket.recv 返回|OUT 之后的包构建、发送队列/内核、网络栈和接收线程等待|纯网络或纯回调调度|
|读包完成 → Paho 分派 → 用户回调入口|组包、客户端分派及回调入口处理，含 Python 探针开销|内核实际到包时间|
|用户回调入口 → 出口|原业务处理及日志/刷盘尾部，或明确标注的无存储对照|所有这些时间都会推迟下一条入口|

Mosquitto v2.1.2 源码中，IN 在接收消息处理入口，OUT 在真正构包/发包之前；见 [handle_publish.c](https://raw.githubusercontent.com/eclipse-mosquitto/mosquitto/v2.1.2/src/handle_publish.c) 和 [lib/send_publish.c](https://raw.githubusercontent.com/eclipse-mosquitto/mosquitto/v2.1.2/lib/send_publish.c)。因此不能将钩子误标为网卡/内核收发时刻。

每次 native 实验用 20 组 QPC/Python perf_counter 夹取校准，选择最窄夹取区间，映射不确定度约 0.35µs。关联统一使用 observation_id，不靠邻近时间猜配。send 返回前另一进程可能已处理到数据，少数“两个完成点之差”为小幅负值；原值和计数保留，不裁成 0，不当成负的物理网络时延。

## 三、对照与结果

前三组沿用约 1/3 秒/消息（按 flow/water/presence 顺序，每源约一秒）。大 Journal 通过私有数据库预填一万条模拟记录，目的是隔离存储规模；预填不计作网络接收或产品吞吐验证。后续 native 对照加入 broker 钩子；dense-noop 提高采样量，但节奏不是原场景，也不调用 B。

|实验|消息/全部匹配|发布到回调入口最大 ms|回调执行最大 ms|broker IN→OUT 最大 ms|
|---|---:|---:|---:|---:|
|无存储/仅诊断 ACK|120|1.694|0.455|未测|
|原 CLI + 空 Journal|120|4.392|37.896|未测|
|原 CLI + 预填 10000|120|1.900|179.534|未测|
|native + 原 CLI + 预填 10000|120|1.905|216.697|0.0458|
|native + 密集无存储对照|600|2.160|见原始摘要|0.0996|

合计 1080 条无人工延迟注入的诊断消息全部匹配，没有 >=10ms 的入口峰值。这个结果只说明本批未复现，不等于历史峰值不存在或已经修复。

进一步用 90 条独立校准消息，在发送调用前和分派后回调入口前分别注入 20ms，均有原始标记。9 次注入中：6 次被定位到发送前区间，3 次定位到分派→回调入口；全部对应的 >=10ms 峰值被正确匹配，没有未标记峰值。该对照证明仪器具备分层能力，**不是发现了 9 次自然故障**。

前期探索探针与增加 native 钩子后的版本不同，各 run-meta 记录源码哈希；这些组不拼成一个同分布性能总体。最后三组源码哈希已与归档快照核验一致。4 项探针专项检查覆盖分帧/合帧、控制包排除、native 时钟关联和缺失 OUT 必须标 INCOMPLETE。各组自有子进程均退出，临时电源请求均确认恢复。

## 四、对 broker／网络栈／回调的判断

- **broker 内部钩子间处理**：本批未观察到十几毫秒峰值，最大约 0.100ms；不能据此排除历史 broker 读包调度或 OUT 后排队，因为它们不全在此区间。
- **订阅回调**：增加 Journal 规模显著增加执行时间，但本批未使入口同步变慢；历史上一条核心 ACK 又早于慢消息发布至少约 214ms。“看到存储慢就认定它导致那五次入口慢”缺乏证据，原历史尾部与当时系统负载仍未测全。
- **发布端排队**：旧 publish_start 早于实际 socket send，旧记录未测这一段。新增探针与校准已能单独定位这类等待，不能将它从历史候选中漏掉。
- **网络栈与接收线程唤醒**：仍有不可辨识的联合区间。本轮没有 TCP 内核包到达/发出及线程 ready/running 事件；当前进程非管理员，未启用系统范围捕获或修改配置。没有据相邻端点时间差将全部残差归罪于网络栈。

新实验未同时运行原一小时的 B 计算、checkpoint 和全套后台负载，观察器也有开销；样本少、组别顺序未随机化，因此这些是探索性对照，不是硬排除某子系统或给未来故障概率估计。

若继续细分，应在接近原输入、B/存储负载的隔离链路上预先保留这些打点，并补充限定自有 PID/端口的内核 TCP 与线程调度事件。先核对系统跟踪权限和 loopback 支持，不能采集无关全机流量。即使以后重现，也只能归因于新样本，原五条无法凭空恢复缺失时间点。

## 五、两轮核心分析的实验方法与过程思路

这里按“原始数据根因复现”和“延迟来源分层”整理两轮核心分析；此前一小时失败判定是共同起点。

|步骤|第一轮：从失败到确定的输入条件|第二轮：从总延迟到可观测分层|
|---|---|---|
|定义问题|分开采样完整、消息入库、API 可用；跑满不等于业务通过|先问两个时间点之间到底包含哪些等待|
|固定证据|固定提交、依赖、Journal，原库只读并核对前后哈希|绑定 SDK/库/探针与 DLL 摘要，记录时钟校准和组别|
|逐层检查|身份、boot、seq、载荷、发布/接收单调时钟和 UTC|发送 API、socket、broker 钩子、读包、分派、完整回调|
|缩小输入|一小时 10765 条 → 3589 条 flow → 5 个相邻冲突对 → 每对两条|端点总延迟 → 客户端区间 → broker 内部区间及不可分残差|
|重复复现|5 对 × 5 次；首错完整计算 5 次，结果一致|有界真实 broker/客户端短实验，统一 ID 逐条完整关联|
|单变量对照|内存删一条、1000ms±1µs 边界、60/185 秒历史|无存储、空 Journal、预填 Journal；再加 native 打点|
|验证仪器/机制|原始输入失败，控制条件改变后恢复，定位结构性原因|已知 20ms 注入，核验所有峰值被归到正确区间|
|解释影响放大|小重叠 → 两层拒绝 → 180 秒历史重试 → 投影过期 → 503|长回调不必然延迟下一条；时差不必然等于网络耗时|
|限定结论|发生时刻偶发，触发条件确定；不据一小时估计概率|短测未复现不等于排除；缺失内核点不能强行细分|
|下一步|明确时序语义并隔离分析异常，再定向回归与固定版本长测|在有代表性负载下预先布点；按权限补足最底层证据|

可复用的思路是：**先固定事实与观测边界，再缩小输入，用重复、反例和边界对照验证因果，最后明确证据覆盖到哪里。** 保留失败和未知，不把相关性当因果，也不为通过而修改历史分母。

## 六、文件与复跑

- `scripts/mqtt_transport_probe.py`：显式 `--execute`、有界消息数/间隔、私有 loopback broker、原 CLI 包装、分层关联及清理。
- `scripts/mqtt_route_probe.c`：只读 broker 插件；本地构建命令和 SDK/DLL 摘要见 build-and-scope.json，DLL 本身不提交。
- `tests/delivery/test_mqtt_transport_probe.py`：探针结构与缺证据保护检查。
- `docs/audit/mqtt-latency-layers-20261122/`：六组 raw traces、原始合成载荷、摘要、时钟、进程退出和电源释放收据、历史五条边界、源码快照及字节摘要。没有 SQLite 数据库或生产凭据。

示例（应用专用 Python，输出目录必须全新）：

```powershell
gcc -shared -O2 -Wall -Wextra -I 'C:/Program Files/mosquitto/devel' scripts/mqtt_route_probe.c 'C:/Program Files/mosquitto/devel/mosquitto_broker.lib' -o .local/mqtt_route_probe.dll
& ../.venv-app/Scripts/python.exe scripts/mqtt_transport_probe.py --execute --output .local/layers-new --messages 120 --interval 0.3333333333333333 --callback-mode storage --prefill 10000 --broker-plugin .local/mqtt_route_probe.dll
```

这些工具不构成时序语义修复。PR #24 仍为 Draft；一小时可靠性失败、实物与真实云验收缺口均保持原结论。
