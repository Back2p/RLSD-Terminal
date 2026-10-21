# Task110 证据索引

| 文件 | 来源与用途 | SHA256 |
|---|---|---|
| `TASK110_FIXED_SERVER_CPU_TESTS_FINAL.log` | lh4090-node031 固定 Python 环境；四套回归共 70/70；`CUDA_VISIBLE_DEVICES=""` | `13ece65a26bcf400046e7fffcfee68ab836d45af2e82bfce0b69744c6c35ab72` |
| `TASK110_ACTUAL_INPUT_PREFLIGHT_FINAL.json` | 固定数据/M0、运行时代码及依赖身份；CPU Trainer 解析 34 updates；零模型加载/forward/update；未创建 claim/run root/dispatch | `998ded57aca18f718995d1d09960f6d82c59375f2387f7d276b37c5e2c731202` |

最终输入预检的源码 commit 为 `ba7e99a2765b010c44c2e09bd796e1525531067f`，对应 runtime bundle SHA256 `986d5b7753f27925e0debbafb3de3d147d0bf77ee097030d678860dc093fba0e`。本地重新计算了预检中的全部 13 个 runtime/config 文件 SHA，均匹配。

依赖模块束 SHA256：`5af96bee0f9d20a613eb59e36afd42db3ff75d214be92d1c0b28bacaacaa3377`。锁定版本为 Python 3.12.14、torch 2.7.0+cu128、Transformers 4.53.0、PEFT 0.15.2、Accelerate 1.8.1。

真实输入摘要：dataset `12ea28f6d52280ed9fe670ac2a8a985f05b9026fce9898e3ea23ffde5a62c3e6`；manifest `f7906b76010db3ef39a328ea36092a79b76e9a204a9ac5fb0751127cb320bcd8`；M0 tree `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`；Task98 SFT config `e2112fbae7e452a5def1d534c599903db6cefc02f6a636055dfe6cc5cf01594a`。

预检 CLI 本身成功并产生 JSON。此前一次临时 shell inline assertion 因引号写法报错；它发生在 CLI 结束后的外层校验，没有运行训练或改写输入。之后已独立解析 JSON、核对零副作用字段、重新计算 13 个 runtime 文件 SHA，并与服务器副本逐字节比对两份最终证据的 SHA256。

资源快照为只读信息，不含 GPU 使用权批准；`live_gpu_resource_check_performed=false`。未来 dispatch 会在同一启动入口重新检查实时资源和 claim，且仍需另行提供独占 GPU UUID 授权。
