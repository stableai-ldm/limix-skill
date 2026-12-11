# MCP 工具参考

连接 LimiX 后，可在客户端查看当前可用的工具和参数。下表列出预测流程使用的能力。不同客户端可能为工具名称添加前缀。

| 逻辑工具 | 能力 | 已知参数 |
| --- | --- | --- |
| `limix_upload_file` | 上传输入 | `file_text` 或 `file_base64`；可选 `filename/sheet_name/encoding/delimiter` |
| `limix_classify_regress` | 分类／回归 | `data_version_id`、`target_column`、明确的 `mode`；新对象使用 `predict_data_version_id`；可选 `params` |
| `limix_timeseries` | 时序预测 | `data_version_id`、`col_date`、`col_target`、`context_size`、`horizon`；可选 `predict_data_version_id/col_covariates/quantile` |
| `limix_task_get` | 查原任务 | `task_id`，可选 `wait_seconds` |
| `limix_task_result` | 取原结果 | `task_id` |

通过客户端已配置的 LimiX 连接调用这些工具。找不到所需工具时，参见[连接检查](setup.md)。

## 参数与返回注意点

- 上传 CSV、TSV 或 XLSX 时，按工具声明提供完整的 `file_text` 或 `file_base64`。`filename` 用于命名，多工作表文件可能还需要 `sheet_name`。如遇大小限制，按客户端或服务的实际提示处理。[文件传递检查](files.md#调用前检查)
- 分类／回归的 `data_version_id` 是训练版本，`predict_data_version_id` 是独立待预测版本。显式 `mode: classification` 或 `regression`；目标数字编码也可能是类别，不能交给 auto 猜业务含义。
- 缺少待预测表可能返回训练内打分。`params` 为透传字典也不代表任意字段有效，不能据此假定模型、阈值或调参能力。
- 时序任务按实际频率、历史长度与预测跨度准备输入，只传当前工具支持的参数。留出的实际销量只用于本地比较。

## 状态与结果

提交返回真实 `task_id` 后查询原任务。`queued/running` 表示受理或执行中；`done=true` 且 `state=succeeded` 才进入取结果。`failed/cancelled` 是终态；字段冲突或未知状态保持未知并核实，不将 HTTP 200 当作完成。

结果工具的 `task_not_ready` 恢复原任务查询；成功响应可能含 `preview`、完整 `content_base64`、短期 `result_url`、`size_bytes`、`in_sample`、摘要和版本信息。`preview` 仅用于预览。请通过工具返回的完整文件、结果内容或临时下载链接取回全部记录。临时链接仅供本次任务使用。

类别／概率、回归值和日期列按实际表头与 `summary.output_columns` 识别，不猜列名或编码。`in_sample` 的含义按服务定义与实际对象核对，不能据此编造模型内部机制。字段整理、对象对应与来源见 [results](results.md)，用户数据的授权验证见 [validation](validation.md)，固定 Demo 的留出评分另见 [demo](demo.md)。
