# arcloom-cli

`python -m arcloom_cli "Where is ORD-1001?" --timeout-once --retry` 运行离线查询。用 `--domain documents` 选择文档问答，或通过 `--profile` 和 `--plugin` 选择已安装的入口。`--model` 使用 `ARCLOOM_API_BASE` 和 `ARCLOOM_API_KEY` 连接兼容端点。`--skills-dir` 需要安装 arcloom-skills。安装下列测试包后，运行 `python examples/policy_demo.py` 比较两个检索提供者。

## 安装和验证

Python 3.9+。在当前仓库根目录运行。下列命令假设依赖仓库已按原名检出到同级目录。

```shell
python -m pip install ../arcloom ../arcloom-shipping ../arcloom-documents ../arcloom-single-tool ../arcloom-chat-completions ../arcloom-retry ../arcloom-json-state ../arcloom-jsonl ../arcloom-policy-context ../arcloom-policy-aliases ../arcloom-policy-basic ".[test]"
python -m unittest discover -s tests -v
```

[ArcLoom 核心](https://github.com/ArcLoomHQ/arcloom)
