# Task101只读命令记录
# 时间：2026-10-20T09:47:51Z；主机：lh4090-node031
# 所有命令只读取 /mnt/data/ywj 内自有目录；未使用 sudo、未触碰其他用户目录。

ssh -p 56015 -o BatchMode=yes -o ConnectTimeout=10 ywj@120.221.130.26 'hostname; date -Is'
# hostname=lh4090-node031

df -hT /mnt/data/ywj
df -B1 --output=size,used,avail,pcent /mnt/data/ywj
df -i /mnt/data/ywj
findmnt -T /mnt/data/ywj -n -o SOURCE,FSTYPE,TARGET
# ext4, /dev/mapper/data--vg-data--lv, mount target /mnt/data

quota -s -u ywj
# 未运行成功：quota: command not found；用户配额 UNKNOWN。

ionice -c3 nice -n19 du -x -d1 -B1 /mnt/data/ywj
# 只读、低优先级；返回码 1，19 个目录 Permission denied；Top-path 数据保留并标注 PARTIAL。

ionice -c3 nice -n19 du -x -d1 -B1 <精确列入报告的一级子目录>
# 用于恢复、训练、模型、缓存、Task86/88/89/96 的一级子目录分类；其中 SETA 有 10 个不可读路径，标注不完整。

python3只读脚本读取 Task86 manifest 中 10 个 SIF 路径，逐个以 SHA256 流式验证
# 10/10 实际文件 SHA256 与冻结 manifest 相同；未启动容器或模型。

python3只读脚本读取六个模型的 summary/trajectory/journal 字段和 SHA256
# 只读取汇总字段、命令动作与 return-code 元数据；未导出 API key 或模型原始回答。

# 审计范围外未执行：删除、移动、chmod/chown、清缓存、模型/GPU/API调用。
