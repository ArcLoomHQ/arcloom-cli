# arcloom-cli

`python -m arcloom_cli "Where is ORD-1001?" --timeout-once --retry` 运行离线查询。用 `--domain documents` 选择文档问答，或通过 `--profile` 和 `--plugin` 选择已安装的入口。`--model` 使用 `ARCLOOM_API_BASE` 和 `ARCLOOM_API_KEY` 连接兼容端点。`--skills-dir` 需要安装 arcloom-skills。安装下列测试包后，运行 `python examples/policy_demo.py` 比较两个检索提供者。

安装策略包后，`--strategy NAME` 会选择其 `arcloom.strategies` 入口。`--loop` 可切回已有工具循环，两者只能选一个。输出中的 `strategy_steps` 记录策略调度次数，`steps` 记录模型调用次数。安装 `arcloom-reflection` 后运行 `python -m arcloom_cli "概括查单超时后重试成功。" --profile reflection-demo --strategy reflection`，预期调度 3 次、模型调用 3 次、工具调用 0 次。

## 安装和验证

装好 `arcloom-context` 后可以在命令末尾追加 `--context-limit 4096 --reserve-output 512`。默认按完整请求的 UTF-8 字节数估算输入费用，`--token-encoding cl100k_base` 需要额外安装 tiktoken 和对应词表。`--context-artifacts results/context.sqlite --user-id alice` 启用大结果卸载和分页读取，需要 `arcloom-artifacts`。查看 Trace 的 `context_built.details.budget` 或 `context_rejected` 核对预算。

安装 `arcloom-sessions` 及依赖后，使用同一组 `--session`、`--user-id` 和 `--tenant-id` 续聊。默认会话库位于 `results/sessions.sqlite`。`--request-id` 用于重试同一轮，新的问题使用新的 ID。身份参数适用于本地演示，部署时应由应用认证层提供。

```shell
python -m arcloom_cli "Where is ORD-1001?" --session parcels --user-id alice --request-id q1
python -m arcloom_cli "What about that order?" --session parcels --user-id alice --request-id q2
```

第二轮从历史中取回编号，重新调用一次工具。去掉 `--session`、`--user-id` 和 `--request-id` 即可执行一次独立任务。

Python 3.9+。在当前仓库根目录运行。下列命令假设依赖仓库已按原名检出到同级目录。

```shell
python -m pip install ../arcloom ../arcloom-shipping ../arcloom-documents ../arcloom-single-tool ../arcloom-chat-completions ../arcloom-retry ../arcloom-json-state ../arcloom-jsonl ../arcloom-policy-context ../arcloom-policy-aliases ../arcloom-policy-basic ".[test]"
python -m unittest discover -s tests -v
```

[ArcLoom 核心](https://github.com/ArcLoomHQ/arcloom)

## 用独立插件装配上下文

安装相邻的 `../arcloom-context` 0.1.1 或更高的 0.1 系列版本，执行以下两条命令。

```shell
python -m arcloom_cli "Where is ORD-1001?" --context-config examples/context.json
python -m arcloom_cli "Can I return unopened items?" --domain documents --check --context-config examples/context.json
```

离线示例都应返回 `completed`，工具调用一次。打开返回的 `trace`，在 `context_built.details.budget.components` 中查找 `cache=prefix@1` 和 `allocator=dynamic@1`。对照 [示例 JSON](examples/context.json) 和 [插件契约](https://github.com/ArcLoomHQ/arcloom-context/blob/main/docs/contracts.md) 修改选择器。

`--context-config` 与 `--context-limit` 及其配套选项互斥。配置文件能选择已安装的 Python 代码和本地数据源，只能使用可信文件。内置 artifacts 卸载器会同时注册分页工具。会话参数应与授权的插件身份一致。CLI 在正常结束和报错时都会关闭本次按名称加载的上下文组件。

## 锁定整套组件

安装相邻的 `../arcloom-config` 和 `../arcloom-context`。用 `python -m arcloom_config ../arcloom-config/examples/shipping.json --save-lock shipping.lock.json` 创建锁，再运行 `python -m arcloom_cli "Where is ORD-1001?" --config ../arcloom-config/examples/shipping.json --lock shipping.lock.json`。锁不匹配时在运行前停止。`--config` 独占组件选择，仍可配合 trace-dir、会话和请求 ID。未启用会话时，steps 与 tool_calls 为当前运行，tree_steps 与 tree_tool_calls 为累计父子用量。会话的累计数据查 run_finished。
