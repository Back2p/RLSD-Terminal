# Task94 GPU Visibility Preflight

**判定：`TASK94_PRECLAIM PASS`；Task94 claim 尚未创建；可按 Issue #9 条件进入唯一 launch。**

时间：2026-10-19 08:04 UTC（16:04 Asia/Shanghai），服务器 `lh4090-node031`。本报告只覆盖启动前门禁，不包含 DEV 分数。

## 冻结身份

- GitHub repo/branch：`Back2p/RLSD-Terminal`, `codex/task94-gpu-visible-eval-20261019`
- 当前源 commit：`11520c9cf3416867c00dc98d0ff5708ae5f15c74`（父 commit 为 Task94 初始实现 `c4071aa808081a857a6b645006bb60e68add0d0e`）
- 服务器入口 SHA256：`0ec34c59ea74923a12e3f7defe209ccad7e0cff83be7a0f31ad25097c009b4ba`
- shell wrapper SHA256：`99b5aaff74bc7dbad2e546c58c7b4a72d0e32ed3fdc5f2085c88736c4351b679`
- Task93 frozen adapter：取自 commit `fb589dc02237fdc5ed319e77505f56a42589d13d`，SHA256 `74d7fce2f209d43f6fb6e03188063f92dc1ad709427ace660eff4dbbfff6927f`；本地 Git blob `a1ea57a59f058d7c6d4916517647feec8e19e589` 与 Task94 包内 blob 相同。服务器将该只读依赖放在 Task94 自己的 source dir，未向 Task93 封存目录添加文件。
- Task86 harness SHA256：`3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4`
- N20 evaluator core SHA256：`bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`
- 40-slot DEV manifest SHA256：`abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`
- 插值候选：`FP32(0.75*M3 + 0.25*M0)`；tree SHA256 `da677cc2d57d1a119a94fce40c83a2021a1f4db35ab1bbf1806d0a4edb271db0`；399 tensors / 7 shards。

分支中的 6 个文件已按 Git blob SHA 与本地精确核验；服务器副本 `sha256sum -c SHA256SUMS.txt` 通过，Task94 pinned Python 环境 CPU 测试 **11/11 PASS**。

## 运行时与实际进程可见性

- Python：`/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`，3.12.14；PyTorch `2.7.0+cu128`。Frozen `PYTHONPATH` 顺序与 Task93 preflight 完全相同；SkyRL worktree clean，commit `fc591709e31e215c0147db748cb03208bb1c9e8b`。
- 生产 preclaim 进程环境：`CUDA_VISIBLE_DEVICES=null`、`NVIDIA_VISIBLE_DEVICES=null`、`RAY_ADDRESS=null`。父进程 `torch.cuda.is_available=true`、device count=8；设备枚举前后 `torch.cuda.is_initialized=false`。
- 宿主机 8 个冻结 UUID 全部匹配，探针前后显存均为 0 MiB，compute PID 均为空。CPU structural load 将候选以 CPU 加载一次：Qwen3、36 层、8,190,735,360 参数，7/7 shards，missing/unexpected/mismatched keys 均为空，CUDA 初始化仍为 false。
- Ray 使用真实自动发现（没有传 `num_gpus`）：CPU 128、GPU 8。4 个独立 `num_gpus=1` 子任务分别报告 GPU IDs `[0]`、`[1]`、`[2]`、`[3]`，子进程 `CUDA_VISIBLE_DEVICES` 分别为 `0`–`3`，每个 `torch.cuda.is_available=true`、device count=1；4 个物理 UUID 唯一：
  - GPU-76a1c4d1-4f62-4d52-081d-0d3406025924
  - GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7
  - GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39
  - GPU-73ef710e-5c90-9bda-cd02-40f0295154ec
- 四个子进程的 CUDA context 状态均为 `[false, false]`；没有运行 CUDA kernel、模型 forward、推理或 verifier。私有 Ray session 正常 shutdown，Ray processes before/after 均为空。服务器保留的 `verl` Docker 只做只读识别；没有进入、停止或修改任何容器。
- 空掩码负控在独立 stdlib-only 子进程设置 `CUDA_VISIBLE_DEVICES=""`：返回 `TASK94_GPU_ENV_REJECTED_BEFORE_IMPORTS`，`torch_imported=false`、`ray_imported=false`、claim absent、RUN_STARTED absent、Ray actors=0、model calls=0。

## 候选、manifest 与核心谓词

- 候选 tree SHA 与冻结值相同；M0 tree `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`、M3 tree `e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab` 均被识别。共 399 tensors；候选与 M3 在 BF16 比较中 313 tensors / 171,597,473 elements 不同。Tokenizer/prompt gate 为 `prompt_ids_equal_m3=true`，覆盖冻结的 10 个 task。
- 真实 N20 `run_base` 在首个 run-root 动作前被截断：Task90 已成功 preflight 正控制及 Task93 当前格式正控制均到达安全边界（core line 427）；Task92 原始缺少顶层 `free_bytes` 记录被拒绝；低磁盘控制与错误 evaluation identity 控制也被拒绝。另以 Task94 将实际 `free_bytes` 写在持久 preflight 顶层的格式，再次调用同一真实核心谓词并到达 line 427。没有创建 run root。
- Task94 资源预检记录显示：可用磁盘 `780,532,764,672` bytes；预留 `137,438,953,472` bytes（128 GiB）；投影剩余 `643,093,811,200` bytes；最低 free floor `68,719,476,736` bytes（64 GiB）。可用 RAM `524,734,578,688` bytes，高于 128 GiB floor。

## 持久证据与边界

服务器证据哈希：

- `TASK94_GPU_VISIBILITY_PREFLIGHT.json`: `9b0833b4f078aa1798e0fbd097dabc031ebf282dc9c2db3e4b8bd0d6f18a46c7`
- `TASK94_RESOURCE_PREFLIGHT.json`: `fb659fd50a7c8b143397e4e24bc02baf261f4fcfe36817228c56aa59b45f1bf2`
- `TASK94_READY_TO_EVALUATE.json`: `2116135580d5515f593e5131728dd3fddf9b3245acebd86d2230277eccc4a8b8`

Task92 claim SHA256 `cb7c6657ba97dea4f12c5ecaae861e71efd9d29adb2ea912c8f5904796795e0e`、Task93 claim SHA256 `a05239d33e91387aed248beaf5a118526e14e729549643e5a744fe0a50a7d461` 保持原样。Task94 claim、Task94 run root、`RUN_STARTED` 均 absent。preflight 计数：model forward/generation=0、optimizer=0、critic=0、teacher=0、endpoint trajectories=0；另有一次纯 CPU structural checkpoint load，不是推理。

执行器早期两次 preclaim 失败均发生在 claim 前且没有模型行为：一次发现服务器缺少 Task93 source adapter（已将 GitHub 冻结字节放入 Task94 source dir，没有改旧目录）；一次是瞬时 GPU utilization 变化被误当成身份变化（已改为比较 UUID、显存和 PID，不比较瞬时 utilization，并有 CPU 回归覆盖）。最终本轮同进程 preclaim 已 PASS。

**下一步仍受启动时实时门禁约束。** `--launch` 会在其自身同一个 Python 进程重新检查以上门禁、source/hash/环境、deadline 和路径；只有重查仍通过才会独占创建并 fsync 唯一 Task94 claim，然后直接调用冻结 evaluator。当前 preclaim PASS 本身不代表评估已启动，也没有 DEV 成绩。若完整40槽未完成，结果为 `NOT EVALUATED`，不能记作0/40。
