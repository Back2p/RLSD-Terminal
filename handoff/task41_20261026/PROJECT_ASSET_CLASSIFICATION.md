# 项目资产分类

| 资产 | 分类 | 处理 |
|---|---|---|
| Task36 R0；Task39 A/C 最终模型 | KEEP_MINIMAL_CORE | 完整保留权重及身份收据 |
| Task39 A checkpoint/HF、claim、指标、轨迹证据 | KEEP_MINIMAL_CORE | 本轮不删除 A 文件 |
| Task39 TRAIN10 / 重建 EVAL16 SIF、Verifier、源树 | KEEP_MINIMAL_CORE | 不触碰 |
| Task03 step5/step10 FSDP 恢复包 | AUTO_DELETE_ELIGIBLE | 删除精确 28 文件；失去中间步训练恢复能力 |
| Task03 step5/10/20 HF exports | KEEP_MINIMAL_CORE | 三份全部保留，不宣称与 FSDP 状态字节等价 |
| Task03 step20 最终训练 checkpoint | KEEP_MINIMAL_CORE | 保留 |
| Task04、N36、其他历史文件、缓存 | OUT_OF_SCOPE | 不在本次删除清单 |
| 师兄 `verl` 容器及其他用户资产 | KEEP / OUT_OF_SCOPE | 不停止、不修改、不进入 |

