# LimiX Skill

在智能体对话中使用 LimiX 做分类、回归和时序预测。附上表格，说明想预测什么，Skill 会整理数据，通过 MCP 提交给 LimiX，并取回每条记录或每个时间点的预测结果。

版本 `1.0.0` · [API 文档](https://api-docs.stable-ai.cn/) · [稳准智能官网](https://www.stable-ai.cn/)

## 安装与更新

将包含 `SKILL.md` 的整个 [limix 文件夹](skills/limix/) 导入支持 Skill 的客户端，或复制到客户端的技能目录。使用 ZIP 安装包时，先解压再导入。更新时，用新版替换原来的 Skill，已有的 MCP 连接可以继续使用。

安装后，可以在对话中说「给我看看咖啡店样例」，查看随包提供的合成经营数据。预览样例无需 MCP Key。[查看样例数据](skills/limix/assets/demo-preview.csv)

## 连接 LimiX MCP Server

提交预测需要连接 LimiX MCP Server。客户端已有可用连接时，可直接使用。

1. 登录 [MCP 控制台](https://platform.stable-ai.cn/)，在「我的 Key」中创建 MCP Key。
2. 在客户端添加远程 MCP 服务，地址填写 `https://platform.stable-ai.cn/mcp`，传输方式选择 `Streamable HTTP`。
3. 在客户端的 Bearer Token 栏填入 Key。如果客户端使用自定义请求头，将 `Authorization` 的值设为 `Bearer <MCP Key>`，把占位符换成自己的 Key。

连接成功后，可在客户端的工具列表中看到 LimiX 的上传和预测工具。[JSON 配置示例与连接检查](skills/limix/references/setup.md)

## 使用自己的表格

在对话中附上 CSV、TSV 或 XLSX 表格，并说明预测目标。如果提供的是本地路径，客户端需要能够读取并上传完整文件。

| 预测任务 | 提供的数据 | 得到的结果 |
| --- | --- | --- |
| 哪些新订单可能延期（分类） | 已标记是否延期的历史订单，以及待判断的新订单 | 每笔新订单预计延期或按时 |
| 各门店今天的营业额是多少（回归） | 含实际营业额的历史经营记录，以及各门店今天已知的数据 | 每家门店的预计营业额 |
| 下周每天会卖出多少杯咖啡（时序） | 按日期记录的历史日销量，预测时长为 7 天 | 未来 7 天逐日的预测销量 |

任务提交后，请保留任务编号。对话中断或只看到部分结果时，可凭原编号查询进度并取回完整结果文件。

产品授权与商务合作请联系 [stableai@stable-ai.cn](mailto:stableai@stable-ai.cn)。
