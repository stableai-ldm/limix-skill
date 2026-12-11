<p align="center">
  <img src="skills/limix/assets/limix.png" width="64" height="64" alt="">
</p>

<h1 align="center">LimiX Skill</h1>

<p align="center">在智能体中使用 LimiX，为表格数据做分类、回归和时序预测。</p>

<p align="center">
  <a href="https://github.com/stableai-ldm/limix-skill/raw/refs/heads/main/limix-skill-1.0.0.zip"><img src="skills/limix/assets/readme/version.svg" alt="下载 LimiX Skill 1.0.0"></a>
  <a href="LICENSE"><img src="skills/limix/assets/readme/license.svg" alt="Apache 2.0 许可证"></a>
</p>

<p align="center">
  <a href="https://api-docs.stable-ai.cn/?doc=mcp-server&amp;lang=zh-CN">API 文档</a> ·
  <a href="https://www.stable-ai.cn/">稳准智能官网</a>
</p>

## 安装与更新

1. [下载 ZIP 安装包](https://github.com/stableai-ldm/limix-skill/raw/refs/heads/main/limix-skill-1.0.0.zip) 并解压，得到 `limix/` 文件夹。从仓库安装时，可以直接使用 [limix 文件夹](skills/limix/)。
2. 在客户端导入整个文件夹，或用文件管理器把它放入项目的技能目录。对于使用 `.agents/skills/` 的客户端，安装后的文件路径是 `.agents/skills/limix/SKILL.md`。

新开一个对话，输入「给我看看咖啡店样例」，可以预览随包提供的合成经营数据。预览无需 MCP Key。[查看样例数据](skills/limix/assets/demo-preview.csv)

更新时，用新版 `limix/` 替换旧文件夹。已有的 MCP 连接可以继续使用。

## 连接 LimiX MCP Server

调用 LimiX 预测服务时，请使用自己的 MCP Key。客户端已有可用连接时，可直接提交预测。

1. 登录 [MCP 控制台](https://platform.stable-ai.cn/)，在「我的 Key」中创建 MCP Key。
2. 在客户端添加远程 MCP 服务，地址填入 `https://platform.stable-ai.cn/mcp`，传输方式选择 `Streamable HTTP`。
3. 在 Bearer Token 栏填入 Key。如果客户端使用自定义请求头，将 `Authorization` 设为 `Bearer <MCP Key>`，把占位符换成自己的 Key。

连接成功后，可在客户端的工具列表中看到 LimiX 的上传和预测工具。[JSON 配置示例与连接检查](skills/limix/references/setup.md)

## 使用自己的表格

在对话中附上 CSV、TSV 或 XLSX 文件，说明要预测什么。如果提供本地文件路径，请确认客户端可以读取文件。

| 任务 | 提供的数据 | 返回结果 |
| --- | --- | --- |
| 分类 · 哪些新订单可能延期 | 已标记是否延期的历史订单，以及待判断的新订单 | 每笔新订单预计延期或按时 |
| 回归 · 各门店今天的营业额是多少 | 含实际营业额的历史经营记录，以及各门店今天已知的数据 | 每家门店的预计营业额 |
| 时序预测 · 下周每天会卖出多少杯咖啡 | 按日期记录的历史日销量，预测时长为 7 天 | 未来 7 天每天的预计销量 |

任务提交后，请保留任务编号。对话中断或只看到部分结果时，可以用原编号查询进度、取回完整结果。

产品授权与商务合作请联系 [stableai@stable-ai.cn](mailto:stableai@stable-ai.cn)。
