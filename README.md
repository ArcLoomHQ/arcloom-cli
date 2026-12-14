# arcloom-cli

用命令行选择场景、策略和插件，运行任务并定位轨迹。

**Python 3.9+** · [版本 0.1.8](pyproject.toml) · [源码](src/) · [ArcLoom 内核](https://github.com/ArcLoomHQ/arcloom) · [Apache-2.0](LICENSE)

## 安装

在 [ArcLoomHQ](https://github.com/ArcLoomHQ) 下检出以下依赖仓库，与本仓库放在同一级目录。安装命令包含下方示例和测试所需的本地组件。

[arcloom](https://github.com/ArcLoomHQ/arcloom)、[arcloom-shipping](https://github.com/ArcLoomHQ/arcloom-shipping)、[arcloom-single-tool](https://github.com/ArcLoomHQ/arcloom-single-tool)、[arcloom-documents](https://github.com/ArcLoomHQ/arcloom-documents)、[arcloom-chat-completions](https://github.com/ArcLoomHQ/arcloom-chat-completions)、[arcloom-retry](https://github.com/ArcLoomHQ/arcloom-retry)、[arcloom-json-state](https://github.com/ArcLoomHQ/arcloom-json-state)、[arcloom-jsonl](https://github.com/ArcLoomHQ/arcloom-jsonl)、[arcloom-policy-context](https://github.com/ArcLoomHQ/arcloom-policy-context)、[arcloom-policy-basic](https://github.com/ArcLoomHQ/arcloom-policy-basic)、[arcloom-policy-aliases](https://github.com/ArcLoomHQ/arcloom-policy-aliases)、[arcloom-config](https://github.com/ArcLoomHQ/arcloom-config)、[arcloom-durable](https://github.com/ArcLoomHQ/arcloom-durable)、[arcloom-artifacts](https://github.com/ArcLoomHQ/arcloom-artifacts)、[arcloom-sessions](https://github.com/ArcLoomHQ/arcloom-sessions)、[arcloom-context](https://github.com/ArcLoomHQ/arcloom-context)、[arcloom-skills](https://github.com/ArcLoomHQ/arcloom-skills)、[arcloom-reflection](https://github.com/ArcLoomHQ/arcloom-reflection)

激活虚拟环境，在本仓库根目录执行。

```shell
python -m pip install ../arcloom ../arcloom-shipping ../arcloom-single-tool ../arcloom-documents ../arcloom-chat-completions ../arcloom-retry ../arcloom-json-state ../arcloom-jsonl ../arcloom-policy-context ../arcloom-policy-basic ../arcloom-policy-aliases ../arcloom-config ../arcloom-durable ../arcloom-artifacts ../arcloom-sessions ../arcloom-context ../arcloom-skills ../arcloom-reflection ".[test]"
```

## 快速开始

调用安装好的命令行模块并解析 JSON 输出。将以下代码保存到临时目录下的 `demo.py`，用当前环境执行 `python demo.py`。

```python
import json
import subprocess
import sys
from tempfile import TemporaryDirectory

with TemporaryDirectory() as folder:
    cmd = [sys.executable, "-m", "arcloom_cli", "Where is ORD-1001?", "--trace-dir", folder]
    result = json.loads(subprocess.check_output(cmd))
    print(result["status"], result["tool_calls"])
```

预期输出

```text
completed 1
```

## 使用说明

### 单次运行控制

`--timeout 10` 给单次任务传递 10 秒协作期限。可重复使用 `--allow-tool` 和 `--deny-tool` 收窄原 Profile 权限。使用 --config 时在配方的 access 字段设置权限。结果中的 known_tokens 仅计已知用量，missing_usage 计缺失的请求，effects 是已声明写入的回执，unknown 需由领域复核。持久会话的任务控制使用队列 API。

`python -m arcloom_cli "Where is ORD-1001?" --timeout-once --retry` 运行离线查询。用 `--domain documents` 选择文档问答，或通过 `--profile` 和 `--plugin` 选择已安装的入口。`--model` 使用 `ARCLOOM_API_BASE` 和 `ARCLOOM_API_KEY` 连接兼容端点。`--skills-dir` 需要安装 arcloom-skills。安装下列测试包后，运行 `python examples/policy_demo.py` 比较两个检索提供者。

安装策略包后，`--strategy NAME` 会选择其 `arcloom.strategies` 入口。`--loop` 可切回已有工具循环，两者只能选一个。输出中的 `strategy_steps` 记录策略调度次数，`steps` 记录模型调用次数。安装 `arcloom-reflection` 后运行 `python -m arcloom_cli "概括查单超时后重试成功。" --profile reflection-demo --strategy reflection`，预期调度 3 次、模型调用 3 次、工具调用 0 次。

装好 `arcloom-context` 后可以在命令末尾追加 `--context-limit 4096 --reserve-output 512`。默认按完整请求的 UTF-8 字节数估算输入费用，`--token-encoding cl100k_base` 需要额外安装 tiktoken 和对应词表。`--context-artifacts results/context.sqlite --user-id alice` 启用大结果卸载和分页读取，需要 `arcloom-artifacts`。查看 Trace 的 `context_built.details.budget` 或 `context_rejected` 核对预算。

安装 `arcloom-sessions` 及依赖后，使用同一组 `--session`、`--user-id` 和 `--tenant-id` 续聊。默认会话库位于 `results/sessions.sqlite`。`--request-id` 用于重试同一轮，新的问题使用新的 ID。身份参数适用于本地演示，部署时应由应用认证层提供。

```shell
python -m arcloom_cli "Where is ORD-1001?" --session parcels --user-id alice --request-id q1
python -m arcloom_cli "What about that order?" --session parcels --user-id alice --request-id q2
```

第二轮从历史中取回编号，重新调用一次工具。去掉 `--session`、`--user-id` 和 `--request-id` 即可执行一次独立任务。

[ArcLoom 核心](https://github.com/ArcLoomHQ/arcloom)

### 用独立插件装配上下文

安装相邻的 `../arcloom-context` 0.1.1 或更高的 0.1 系列版本，执行以下两条命令。

```shell
python -m arcloom_cli "Where is ORD-1001?" --context-config examples/context.json
python -m arcloom_cli "Can I return unopened items?" --domain documents --check --context-config examples/context.json
```

离线示例都应返回 `completed`，工具调用一次。打开返回的 `trace`，在 `context_built.details.budget.components` 中查找 `cache=prefix@1` 和 `allocator=dynamic@1`。对照 [示例 JSON](examples/context.json) 和 [插件契约](https://github.com/ArcLoomHQ/arcloom-context/blob/main/docs/contracts.md) 修改选择器。

`--context-config` 与 `--context-limit` 及其配套选项互斥。配置文件能选择已安装的 Python 代码和本地数据源，只能使用可信文件。内置 artifacts 卸载器会同时注册分页工具。会话参数应与授权的插件身份一致。CLI 在正常结束和报错时都会关闭本次按名称加载的上下文组件。

### 锁定整套组件

安装相邻的 `../arcloom-config` 和 `../arcloom-context`。用 `python -m arcloom_config ../arcloom-config/examples/shipping.json --save-lock shipping.lock.json` 创建锁，再运行 `python -m arcloom_cli "Where is ORD-1001?" --config ../arcloom-config/examples/shipping.json --lock shipping.lock.json`。锁不匹配时在运行前停止。`--config` 独占组件选择，仍可配合 trace-dir、会话和请求 ID。未启用会话时，steps 与 tool_calls 为当前运行，tree_steps 与 tree_tool_calls 为累计父子用量。会话的累计数据查 run_finished。

`--config` 通过 `read_recipe` 读取场景覆盖和外部输入，与 `python -m arcloom_config` 使用相同的继承顺序。使用 `--lock` 时，部署前生成的文件指纹与本次输入不一致会在组装前失败。需要 `arcloom-config>=0.1.4`。

## 测试与验证

在仓库根目录运行[测试用例](tests/)。

```shell
python -m unittest discover -s tests -v
```

上面的快速示例和回归测试不需要远程模型凭据。提交问题时请附上 Python 版本、最小输入和预期结果，并删去本地凭据与用户数据。

## 许可证

本项目采用 [Apache License 2.0](LICENSE)，SPDX 标识为 `Apache-2.0`。
