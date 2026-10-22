# Task130 FileNotFoundError 语义审计

状态：`EXPECTED_NEGATIVE_FILE_ABSENCE`（两处均 VERIFIED）

本审计只读取 Task129 已封存的证据以及冻结任务文件；没有运行冻结 Verifier、参考解或修改 Task129 文件。Task129 仍为 `FAILED / ONE_SHOT_CONSUMED`，其 Pristine reward 未取得。

## 证据与判定

| 核验项 | 结果 | 身份证据 |
|---|---|---|
| Task129 JUnit | 4 个用例、4 个 failure、0 个 execution error；其中 2 个 `AssertionError`、2 个 `FileNotFoundError` | JUnit SHA256 `b975a9c154fbf07324b102c6bca79c81a285ac8738f2ed311a0089a3ea1d002b` |
| 冻结测试源码 | 两个 FileNotFoundError 都出现在测试函数执行阶段，目标属于任务要求产生的输出；不是 collection、fixture/setup 或测试依赖文件 | `tests/test_final_state.py` SHA256 `4c12e08e66ca5350bb42d2c22e2a6be486d56d8eaabf8f109ffe34c7a922fd15` |
| 目标绑定 | 两个 JUnit case 身份与缺失目标路径分别用 SHA256 绑定；目标哈希与冻结测试中的两项输出读取目标一致 | case/path SHA256：`577327f2cc564dfc0ea231cc9add68082e2b728273dbc80c4b951317777f2d4e` → `635292aaeefc6e8fd3b19178659d7f3d42d67cd9e739751c03d222539204751c`；`3384fe37f6bc709fc67ef79f4149db869b5e0bf6409c6a91b2bd7012448fc8f8` → `df08ff9d4c1b4b5c63c828bc43894bdf6f3143bf27aefc262622960b2e24dab0` |
| 初始状态 | 两个输出目标在 Pristine 快照中不存在，符合尚未执行任务操作的状态 | 初始快照 SHA256 `a42b21f82afef89598a7fc8fcaa0c97060e5b62405c622e05b4d56d0283f5b01` |
| 参考解关联 | 冻结参考脚本会创建上述输出；参考解文件本身未运行 | 参考脚本 SHA256 `c586c1958360dfb080870e71d66135c5ee0af4b71f498fc5b2f2e49fc5a81fef` |
| 历史旁证 | Task87 对相同任务记录过历史 pristine=0、reference=1；只说明历史环境曾有正反例，不替代 Task130 当前资格验证 | 历史资格记录 SHA256 `4725ec2ca3f0d3ac9b30213ea6da6d01e93c92fa9f2d393f42f1624a617d2ca3` |

原始文件名、绝对目标路径、测试断言正文和参考解内容不在此报告中公开；原始证据仍保留于受控服务器。SHA256 只用于把审计判断绑定到输入，不单独证明测试语义。

## 结论

两处异常均归类为 `EXPECTED_NEGATIVE_FILE_ABSENCE`：它们是测试主体读取任务应生成、但 Pristine 状态尚不存在的输出。该结论不扩展为“所有 FileNotFoundError 都是有效负例”。未列入冻结 case/path 哈希对的文件缺失、fixture/setup/import/collection 错误、超时、测试数量不足或结果互相矛盾，均不得产生 reward。

本节是对 Task129 证据的只读语义裁定，不写入 Task129 的 reward、completion receipt 或状态。
