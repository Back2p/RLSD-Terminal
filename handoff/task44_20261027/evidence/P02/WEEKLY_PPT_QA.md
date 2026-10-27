# Task19｜三页周会 PPT 质量审计

## 版本与范围

- 统计基线：`0491576503d16cf1c929a5d9245fc7c4d0cf6ea5`。
- 独立分支：`codex/task100-weekly-ppt-20261020`；不修改 main、统计分支或封存实验资产。
- 交付：3 页原生可编辑 PPTX、3 张逐页 PNG、约 3 分钟逐页讲稿、生成源码。
- 本轮只有文档生成、CSV 算术、冻结 manifest 只读核查；没有 GPU、模型、训练、评估或 claim。

## 模板匹配

参考用户指定的 [Academic HTML 模板](https://masaki39.net/marp-mcp/example-default-academic-style.html)，实际读取 CSS 并检查第13页 Study Design 的渲染。
沿用 1280×720、白底、`#800000` 酒红标题和分隔线、`#f8f9fa` 浅灰流程框、`#dee2e6` 边框；根据 Issue19 使用浅灰表头和酒红高亮 M3。HTML 模板并非 PPTX 母版，已重建为原生文本、形状与表格，不是整页截图。中文使用 PingFang SC；目标电脑缺字体时可能替换，未宣称跨平台字体效果完全一致。

## 逐页内容与数值核对

| 页 | 标题与主要内容 | 核验 |
|---|---|---|
| 1 | 本周比较了 SFT、GRPO 与 Hindsight 的训练路线 | M0→M2→M3；分别 SFT17U、GRPO5U；分支从正确的 M0、M2、M3 出发。H-only 指 Hindsight-only，U 指 optimizer update。Task98虚线标未评估。 |
| 2 | M3 最高为24/40，增加训练量未必更好 | 20、9、24、15、17、8/40 均由原始配对CSV重算；相对M0为0、−27.5、+10、−12.5、−7.5、−30pp；Task98为—。 |
| 3 | M3净增4个成功槽，仍需独立对照验证 | M3/M0新增8、丢失4；M3/M2新增15、丢失0；Task89/M3新增5、丢失12。区分描述比较、任务相关性与因果解释。 |

原始 CSV 未改动，SHA256：`ed5d41c7fe94d8cb5bc6b2e6ac06ef31a96be702681b78f4ff8f2c7df580f34e`；40条、40个唯一三元键。Task89完整配对为both12/M3-only12/Task89-only5/neither11。

## 三项叙事校准

1. 更正简报“各有12个单方成功槽”为 M3-only12、Task89-only5；Task89相对M3−17.5pp，相对M0−7.5pp。
2. 冻结manifest只读核验：`seed`与`eval_seed`均为311/313，各配slot0/1；sampling.temperature=0。不把历史训练seed17等同于评估seed，不再称“40次单seed测试”。未在本轮重新追溯各训练进程RNG初始化调用；PPT仅使用已核实的固定槽位口径。
3. M0已是merged-SFT模型，不是rawQwen3；M3最高不等于SFT因果优势；Task98未评估不等于算法负结果。

另外修正证据索引一处来源错指：48/265最终认证数据引用Task98 closeout，不使用更早Task87候选盘点作为该数字的直接依据。

## 可编辑性与渲染

- PPTX结构检查：3页，0项结构错误；布局/字体检查0项错误、0项警告。
- 原生对象：第一页39个形状；第二页1张原生表；第三页1张原生表。文本和流程节点均可编辑，非截图页。
- 最终PPTX重新导入成功；逐页PNG由最终文件重新渲染。
- 已逐页目视检查：标题、箭头、表格、页脚无可见遮挡或截断；初稿流程节点换行重叠已修复后重渲染。
- 表格正文24px=18pt，主要正文约18–21pt；标题34px=25.5pt，页脚约12.75pt。页脚是边界说明，不承载主结论。
- 未在原生 Microsoft PowerPoint 中手动拖动、保存和重开验证；当前“可编辑”依据PPTX原生对象结构与重新导入。未声称Google Slides或跨平台渲染已验证。
- 模板的流程框和酒红分隔线保留；为长中文结论标题与7行结果表上移内容区，无额外封面或装饰插图。

## 讲稿及证据

逐页约60秒，合计约3分钟；具体口速由报告者掌握，未冒充真人计时。讲稿已移除请求计数、堆栈、详细task ID，保留在证据索引供追问。
主要来源见 [WEEKLY_EVIDENCE_INDEX.md](WEEKLY_EVIDENCE_INDEX.md)；PPT备注内同步附来源与完整配对数。Task98 Attempt02/03各SFT34/34，仅02完成merge，GRPO与DEV均无；页内概括，讲稿备注保留差异。
