# Task135｜index135 冻结语义审计

## 裁决

**`TASK135_STATIC_SEMANTICS_QUALIFIED`**。这只表示本任务的冻结源码语义、路径身份和负例合同已完成静态核实；不表示环境已合格，也不表示 Reference 已成功。

Task122、Task123 的 index135 冻结源树身份均为 `4db9fb21c31d850314d14ecc26ecc7e690cca17ae3707998d08b4f245179fb7a`，本次在服务器固定 Python 3.12.14 上再次计算后相同：10 个文件，共 123,519 字节。Task122 manifest、Task123 build/qualification manifests、Task133 旧策略、Task134 阻断回执及实际静态分析器均由文件 SHA256 绑定，明细见冻结策略和覆盖结果。

没有修改冻结任务文件、Task133 旧策略或 Task134 运行文件。没有创建 Claim/run root，没有构建镜像、运行冻结 Verifier 或 Reference，也没有启动 Docker、模型或 GPU。

## 五个冻结 Verifier 用例

GitHub 交付只使用 testcase ID、源码段与路径哈希，不发布任务路径或测试/参考内容。

| 用例 ID 前缀 | 静态访问类别 | Reference 关系 | Pristine 合同 |
|---|---|---|---|
| `0b879d2d` | 读取一份 Reference 应创建的文件；先 `exists()`，随后经冻结 helper 读取内容 | 对应一个目标文件 | 文件缺失时只允许精确的源码 guard `AssertionError`（line 98，对应 assertion SHA）；`FileNotFoundError` 不允许 |
| `78b3ea72` | 检查进程表中的命令文本，不读取任务文件 | 不对应文件输出 | 干净初态应 PASS；若发现进程，属于环境/状态异常，不是 reward=0 的任务负例 |
| `8fa27738` | 检查 Reference 产物目录的存在和目录类型 | 对应一个 Reference 创建的目录 | 目录不存在时，精确的 line 69 `AssertionError` 是任务负例；目录存在且符合初态规则时该用例 PASS；其他状态 INVALID |
| `afd35f18` | 读取一份 Reference 应创建的文件；先 `exists()`，再经 helper 读取 | 对应一个目标文件 | 文件缺失时只允许精确的 line 146 `AssertionError`；`FileNotFoundError` 不允许 |
| `db5cf8e3` | 检查并读取一份 Reference 应创建的文件，另检查该文件元数据 | 对应一个目标文件 | 文件缺失时只允许精确的 line 74 `AssertionError`；`FileNotFoundError` 不允许 |

五个 testcase 的完整 case ID、AST 源码段、所有 assertion 行/哈希及访问操作均已写入策略。三处内容读取覆盖率为 **3/3**；另两项是目录状态和进程表检查，不是遗漏的文件读取。所有内容读取路径都匹配 Reference 中静态可识别的目标文件；没有静态任务输入文件读取。

## Pristine 与初态规则

1. 三个目标文件必须在 Pristine 初态不存在。初态测试的三个 `exists()` 检查及对应路径哈希都已列入策略。
2. 任务目录可以不存在；也可以存在，但不得包含这三个 Reference 目标产物。冻结初态测试允许目录含有其他无关条目，并不要求目录严格为空。这一点比旧摘要中的“空目录”表述更准确。
3. 该目录作为普通文件、目录枚举失败或目标产物已经存在，均为无效环境初态，不能记作 reward=0。
4. 初态进程检查必须通过。发现匹配进程是状态污染/执行异常，不是任务负例。
5. 在上述初态条件成立时，三个缺失输出用例预期以各自精确 guard `AssertionError` 失败，进程用例 PASS；目录用例根据目录分支 PASS 或以其精确 guard 形成负例。整套测试完整执行后才可判定 Pristine reward=0。
6. 所有未声明的异常、fixture/setup/collection/import 错误、跳过、超时、测试数量不符、JUnit/stdout/退出码不一致均为 INVALID。**任何 `FileNotFoundError` 都不在 Pristine 允许清单中**；如果 `exists()` 后发生竞态而读文件时报 FNF，应拒绝结果。

## Task133 旧映射的复核与修正

Task133 旧策略的三个 testcase→目标路径映射经旧策略 SHA 和冻结源码重新核验，路径绑定均保留。旧策略将这些用例的允许异常写成 `FileNotFoundError`，但源码顺序是先检查 `Path.exists()`，缺失时抛出的预期负例是该行 `AssertionError`，不会正常走到文件读取。Task135 因而将规则收窄为：**按 testcase、assertion 行/哈希和 Reference 目标路径精确匹配 `AssertionError`；彻底移除 FNF 白名单。**

这不是把所有断言失败都当作负例：每个允许失败都绑定到冻结源码中“必要任务产物尚未创建”的特定 guard。后续内容格式、权限、元数据或其他断言失败不能冒充预期 Pristine 结果。

## 静态分析器告警复核

Task134 AST 审计中的 5 条 verifier/初态告警已逐条复核：4 条 `watchdog.sh` 字符串匹配实际来自 `ps` 输出的进程命令筛选；1 条 `iterdir()` 是对已冻结任务目录的有界枚举，并只检查三个目标产物名。它们已从“未知文件路径”中分离，但对应的动态进程状态仍需正式阶段实际观测。

Task134 的 shell 路径扫描对 11 处复合命令告警进行了逐行静态复核，传播了 `cd` 的作用域并区分异步列表的子进程与父 shell。三项 verifier 目标文件和一个目标目录的路径哈希均被确认。另发现两个位于任务工作目录、但不被冻结 Verifier 读取的辅助写入路径；它们只以哈希列出，且不纳入 reward 目标文件。静态写入目标不证明 Reference 运行成功或进程最终清理成功。

该 shell 片段包含后台进程、`kill`/`wait` 和 `set -e` 交互；本任务没有运行它。因此 Reference 的实际文件产物、进程是否完全退出及最终五项测试是否全通过仍是 **NOT RUN / NOT VERIFIED**。未来 Reference 阶段必须从干净初态单次执行，并以完整五项测试全部 PASS、结构化结果无错误/跳过、进程状态符合合同为准；不得以静态分析替代运行结果。

## 生产接入边界

Task135 交付了新的独立语义策略和 fail-closed CPU 合同模块，没有修改或自动接入 Task134 生产 runner。后续若另行申请正式资格运行，必须先让新版本 runner 消费 Task135 policy，并在冻结服务器 Python 上完成集成回归。运行器需能核对失败断言的 testcase、行号/身份和目标路径，执行上述目录条件分支；若结构化 pytest 结果不能证明失败位置，应判 INVALID，而不能回退到宽泛异常白名单。

Task135 不批准也不自动触发新的正式 Claim、Verifier、Reference、环境资格运行或模型评估。
