# MCP 工具参考

下表整理自 2026-11-29 的工具声明快照，供任务准备参考，不证明当前服务可用。每次按宿主实际暴露的工具、Schema 和返回值执行；命名空间前缀可以不同，不用精确名称白名单判断连接是否存在。

| 逻辑工具 | 能力 | 已知参数 |
| --- | --- | --- |
| `limix_upload_file` | 上传输入 | `file_text` 或 `file_base64`；可选 `filename/sheet_name/encoding/delimiter` |
| `limix_classify_regress` | 分类／回归 | `data_version_id`、`target_column`、明确的 `mode`；新对象使用 `predict_data_version_id`；可选 `params` |
| `limix_timeseries` | 时序预测 | `data_version_id`、`col_date`、`col_target`、`context_size`、`horizon`；可选 `predict_data_version_id/col_covariates/quantile` |
| `limix_task_get` | 查原任务 | `task_id`，可选 `wait_seconds`（此快照 0–15） |
| `limix_task_result` | 取原结果 | `task_id` |

仅发现本任务需要的能力。使用宿主经核实的工具发现或统一调用入口；缺工具时读 [setup](setup.md)，不通过 Shell/Python/curl 自行构造 JSON-RPC。额外的因果、解释、治理等工具不属于本 Skill 的预测流程。

## 参数与返回注意点

- 上传快照支持 CSV/TSV/XLSX、原文件不超过 5 MB；以当前部署实际限制为准。`filename` 仅是元信息，服务端最终必须收到实际 `file_text` 或 `file_base64` 内容。当前 Schema 未声明的路径或 URL 参数不能自行添加；路径、URL、`@路径` 都不等于正文。调用前按 [文件传递检查](files.md#调用前检查) 核实。Base64 长度不是原文件大小，XLSX 可能要求补 `sheet_name`。服务文件上限与宿主调用容量是不同限制，分别按证据判断。
- 分类／回归的 `data_version_id` 是训练版本，`predict_data_version_id` 是独立待预测版本。显式 `mode: classification` 或 `regression`；目标数字编码也可能是类别，不能交给 auto 猜业务含义。
- 缺少待预测表可能返回训练内打分。`params` 为透传字典也不代表任意字段有效，不能据此假定模型、阈值或调参能力。
- 时序快照没有 `frequency/model_type` 字段；若当前 Schema 新增则按实际要求填写，否则不能照搬业务 API。上下文、跨度按任务决定；固定样例的具体参数见其 data_contract.json。
- 已观察到时序部署要求历史行数至少 `context_size + horizon`；固定 Demo 按其契约提供足够历史和空目标未来表。普通任务按当前约束确定输入，不能补造历史或上传未来真值。

## 状态与结果

提交返回真实 `task_id` 后查询原任务。`queued/running` 表示受理或执行中；`done=true` 且 `state=succeeded` 才进入取结果。`failed/cancelled` 是终态；字段冲突或未知状态保持未知并核实，不将 HTTP 200 当作完成。

结果工具的 `task_not_ready` 恢复原任务查询；成功响应可能含 `preview`、完整 `content_base64`、短期 `result_url`、`size_bytes`、`in_sample`、摘要和版本信息。此快照 `preview` 仅前 5 行，完整 Base64 可能受 2 MB 限制。若客户端将大响应保存为本地文件，按工具返回的位置读取完整文件后再提取 Base64；不得用 `preview` 还原全部结果。取回真实完整文件后再交付。

类别／概率、回归值和日期列按实际表头与 `summary.output_columns` 识别，不猜列名或编码。`in_sample` 的含义按服务定义与实际对象核对，不能据此编造模型内部机制。字段整理、对象对应与来源见 [results](results.md)，用户数据的授权验证见 [validation](validation.md)，固定 Demo 的留出评分另见 [demo](demo.md)。
