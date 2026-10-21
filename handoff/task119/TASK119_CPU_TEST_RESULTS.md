# Task119｜CPU 测试结果

执行环境：本机 Python 3.14；未加载生产模型、未启动容器、未调用 API、未创建 Claim。

## 结果

| 测试集 | 结果 |
|---|---:|
| Task119 GPU 映射、Claim 隔离与部署身份测试 | 14/14 PASS |
| Task118 历史评估适配器 CPU 回归 | 24/24 PASS |
| Task119 runtime `py_compile` | PASS |
| `git diff --check` | PASS |

Task119 用例覆盖 CSV 清单解析、PCI 地址合法性、冻结 GPU UUID 集合及次序、NVML index 与 PCI-order 不一致拒绝、重复 UUID/index/PCI 拒绝、独立 Claim 和运行路径、Claim 文件摘要序列化、torch/vLLM 已导入后禁止更改映射、固定 evaluator 身份及部署包源文件 SHA 绑定。

上述结果只证明映射规则及控制逻辑的 CPU 行为。真实 CUDA ordinal、GPU capability 与 vLLM 0.9.2 的实际解析仍必须由服务器固定 Python 下的独立真实设备探针确认；未通过探针前不得创建 Claim。

## 可复核命令

```text
python3 -m unittest discover -s handoff/task119/tests -v
python3 -m unittest discover -s handoff/task118/tests -v
python3 -m py_compile handoff/task119/runtime/task119_gpu_device_map.py handoff/task119/runtime/task119_vllm_device_probe.py handoff/task119/runtime/task119_posthoc_eval.py
git diff --check
```

本地测试输出摘要：Task119 `Ran 14 tests ... OK`；Task118 `Ran 24 tests ... OK`。服务器固定 Python 复跑日志将在部署后另行归档。
