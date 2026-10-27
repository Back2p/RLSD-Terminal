# RLSD-Terminal HTML 周会 · 2026-10-26

打开 `index.html`。共 15 页，单文件，全部图表与数据内嵌，离线可演示。

补充版：第 8–10 页展开 694 / bee / a01 的正确产物、六模型代表动作与证据边界；第 11 页补充 952 / a539 的成功行为。代表动作均仅对应 seed311/slot0，不替代四槽完整归因。

- 方向键 / Space：翻页；M：目录；N：逐页讲稿；F：全屏；E：编辑文字。
- `逐页讲解逐字稿.md` 是 15 页完整口播稿；HTML 的 N 讲稿面板同步加载同一份内容。
- 第 5 页可筛选失败题、点击行查看解释；第 6 页可切换配对模型；第 9 页可切换曲线组。
- `assets/` 内提供三个独立 SVG 图表；`data.json` 保存本次展示用的逐槽数据。
- 数据来自已有结果，没有启动新训练、评估或模型 API。
- 引用原始证据的本地链接依赖原工作区；单文件 HTML 本身可独立分享。

重建：`uv run --with matplotlib python build_report.py`。

重点事实：Step3 28/40；历史扩展 SFT 28/40；历史 M3 24/40；DeepSeek Flash 31/40；DeepSeek V4 Pro 36/40。

Step3 与扩展 SFT 各有 8 个独有成功槽。初始化身份仍未证明一致；DEV40 已反复观察，结果不支持因果或盲测泛化声明。

展示设计参考：frontend-slides（GitHub 页面约 31.3k stars）、visual-explainer（约 10.6k stars），检索日期 2026-10-26。只参考设计与组织原则，没有安装外部 skill 或运行其脚本。
