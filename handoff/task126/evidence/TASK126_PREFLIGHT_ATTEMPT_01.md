# Task126 preflight attempt 01

状态：`PREBUILD_BLOCKED`；该检查没有创建 Task126 run root，也没有启动 Docker 容器。

检查顺序先验证 Task 源树身份，再逐项验证冻结文件摘要。源树 SHA256 与已冻结值匹配；执行器随后因自身内嵌的 `tests/test.sh` 单文件期望摘要误录末位，拒绝继续：

- Task126 初始期望：`52d87e5cb768634d6a7bda203b72ea77c802fdb9e8700d3d7cdcf631080c3294`
- 服务器冻结源文件实测：`52d87e5cb768634d6a7bda203b72ea77c802fdb9e8700d3d7cdcf631080c3298`
- 两者相差一个十六进制末位字符。

Task125 的两个已提交清单同样记为 `...3294`。Task126 没有修改 Task125 文件；错误发生在本轮 Claim/运行目录创建前，Task126 路径仍不存在，Task126 标签容器数为 0，且无 Docker build/pull、模型或 GPU 活动。

Task126 修正的是新执行器中的单文件身份常量，不修改冻结任务源。完整源树摘要仍必须匹配原冻结值；随后再次执行全量只读 preflight。若修正后源树与单文件核验不能同时通过，则停止，不运行 Pristine。
