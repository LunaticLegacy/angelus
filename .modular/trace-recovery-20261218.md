# angelus-dogfood-v2 trace 恢复（2026-12-18）

## 故障与授权

`GET /api/sessions/session_0b50fc76b5f4/agents` 在 RunGraph 重放时因 `sqlite3.DatabaseError: file is not a database` 失败。数据库文件头异常，trace.json 仍为 v1；没有实施 v2 迁移。用户确认后端已停止，并授权执行恢复。

## 恢复范围

先复制损坏库到受限临时目录，在副本恢复 SQLite magic、页大小/读写参数、change counter 及页数。counter 来自仍正常的 version-valid-for 字段，页数由整页文件长度复核。完整检查通过后，把原始库和 trace.json 备份，再 fsync 和原子替换数据库。

逐字节对比确认仅偏移 5～28 的 24 字节改变，偏移 32 之后的所有页面完全相同；会话上下文、笔记、执行 manifest 和其他数据库没有修改。没有清空 trace、删除历史或发出模型请求。

备份目录：`.angelus-state/backups/trace-rescue-20261218T082417Z-session_0b50fc76b5f4`

- 原始 SHA-256：`5ec22b48f58e8fa7f9f713c83a1a97a1a325cc846f3028fc9dd0c6930a66b971`
- 恢复 SHA-256：`9ae9257963b282276d60290556a998fe28a907d60cafcc22d0dc685f512c8a0d`

## 验证

- quick_check / integrity_check 均为 ok，外键违规 0。
- 41,047 个 content block 全部通过长度、解压和 SHA-256 校验。
- 61 次执行、3,066 个 calls / attempts、4,068 个工具调用、40,818 个事件可读取。
- 将恢复数据库与执行 manifest/图元数据放入临时 Core，原故障路径 `console_service.agents()` 正常返回 13 个 Agent。

## 尚未闭环

文件头被覆盖的来源尚未确认，不能据此认定 SQLite schema、文件写入工具或模型 API 是根因。此次完成的是数据恢复，需单独追查覆盖来源；保留原始文件作为证据。最近执行的失败状态没有被伪造为完成，原请求未自动重跑。
