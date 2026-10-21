# Task115 产物与身份记录

## 训练身份

- 授权源提交：`18cd6b7a3053c699c9e78e38ddd374044324c696`
- Claim ID：`TASK115-SFT-d39b5319aa864a0d8a348c5368c6aef4`
- Claim SHA256：`a1a58ff2c0b2c8c541ec21ebb51489a08a979a87fccaaf8a850fa17e7c35954b`
- consumed marker SHA256：`7b0f3b0a7286f63fa91ede64fb01066383889ffeddde2b4faa0893f5bff3780b`
- run-start SHA256：`502ba9af817155472c19a669f5c232532077e4e6c80ad9973ff9d4acf558a4e4`
- failure receipt SHA256：`ae2395f2d89ffed4165f983542248406bcd54a6ad34f613e683081ad2e4196ef`
- Failure receipt：`TASK98_SFT_ONLY_FAILURE_V1`, `SFT_ONLY_FAILED`, `TorchrunNonZeroExit`, return code 1，`retry=false`、`resume=false`
- Completion receipt：未生成

## Adapter 中间产物

服务器路径：

`/mnt/data/ywj/task115_sft_only_20261021/attempt_01/run/adapter`

独立只读文件清点与摘要核验得到：

- 11 个文件，46,603,507 bytes；
- `task98_sorted_sha256_file_inventory_v1` 文件树 SHA256：`7588c5f71f47f186aef538cbe20b52d0eba2cde0ee4df44222e050631440733b`；
- `adapter_model.safetensors` SHA256：`aa397321f813d8b332b86d0ccb87bb307f5d58cef2267a7880286608634678c6`。

这是训练过程中落盘、但没有通过 SFT-only 完成回执校验的中间产物。**不得将其视为有效 SFT adapter、Merge 输入或 M2′。** 模型权重没有复制到 GitHub。

## 冻结输入身份

| 输入 | SHA256 |
|---|---|
| Task97 数据集 | `12ea28f6d52280ed9fe670ac2a8a985f05b9026fce9898e3ea23ffde5a62c3e6` |
| 数据 manifest | `f7906b76010db3ef39a328ea36092a79b76e9a204a9ac5fb0751127cb320bcd8` |
| M0 模型树 | `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db` |
| M0 receipt | `14760d3e9f004b15f13bd44b1b153ea2652d0df796ba5b288cd9c22a7d601402` |
| M0 config | `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30` |
| patched Trainer | `5439ffe070b77685d77dc236356d0e8631c4ae0de4f0250f61ae5ef259aa1e88` |
