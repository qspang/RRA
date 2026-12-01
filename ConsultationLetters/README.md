# 协议征询函智能体

第四个智能体独立运行，负责工程及协议清单导入、征询事项和附件管理、知识库检索、模型起草、人工复核、Word／Excel／ZIP 导出以及发函与回复登记。支持九类函件，涵盖一般路径、接地极、河道航道、公路、压矿、民航、铁路、地震和军事协调。首次征询只使用本次路径，检索排序前排除多方案和优化调整类参考，并对起草、编辑和导出内容执行措辞校验。

本模块与路径报告共用[提交历史与开发交接记录](../RoadDescription/changesummary.txt)。

## 启动

从仓库根目录进入 `ConsultationLetters`。需要 Node.js 22+ 和 Python 3.10+。Word 导出、Excel 解析和文档提取使用 Python 依赖。

```sh
cd ConsultationLetters
npm ci
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env.local
npm run check:setup
```

配置完成后，在两个终端分别运行：

```sh
npm run dev:backend
npm run dev:frontend
```

打开 [协议征询函工作台](http://127.0.0.1:5174/#letters)。本机后端使用 4328 端口。模板起草可用于本机功能检查。模型起草需在设置中填写 OpenAI 兼容的模型地址、名称和密钥，也可在本机 `.env.local` 配置。前端和后端默认仅监听回环地址。

## PostgreSQL 与知识库

可使用有 pgvector 的现有 PostgreSQL 实例，建议为第四个智能体分配独立数据库。也可复制 `database.env.example` 为 `database.env`，填写本机密码后运行：

```sh
docker compose --env-file database.env up -d --wait
```

将 `TX_DATABASE_URL` 写入 `.env.local`。上面的 Docker 示例使用 `postgresql://postgres:<密码>@127.0.0.1:5434/rra_consultation`。密码中的 URL 保留字符需编码。后端初始化功能所需的表和扩展。无数据库连接配置时使用本机文件模式，知识库需连接 PostgreSQL 才能使用。

在「知识与规则」上传有权使用的资料，维护原件、提取文字、适用范围及向量索引，并可按出处核验检索片段。扫描件可先用 OCR 提取和核对文字后再入库。macOS 可用仓库内的归档提取工具。部署者可将独立向量接口配置为 BGE-M3，例如本机 Ollama 或内网兼容服务。默认示例端口是 11434。先启动该服务并备好模型，再启动 Node 后端。切换既有库的向量模型后，运行 `npm run reindex:embedding` 重建索引。正文起草模型和向量模型独立配置。

仓库提供代码、数据库结构、导入导出工具和空白填写模板。工程资料、知识原件、向量库、附件、运行记录和密钥在部署环境中另行配置。使用 `npm run restore:library` 恢复资料时，需自行取得授权的模板库快照和原件目录。数据库备份通过 `npm run backup:database` 执行。可用 `TX_PG_BIN` 指定 `pg_dump` 所在目录。工程附件还需备份存储目录。

## 在 RRA 工作台打开

按 [RRA 工作台部署说明](../RoadDescription/README.md) 安装三个报告智能体使用的工作台前端。启动第四个智能体的两个服务后，在启动 RRA 工作台的终端设置 `RRA_ENABLE_CONSULTATION=1`，例如从 `RoadDescription` 运行 `RRA_ENABLE_CONSULTATION=1 bash run.sh`。点击左侧「协议征询函」，进入独立的征询函页面。页面顶部可返回之前的报告页。此入口适用于本机工作台。环境变量默认关闭。

## 测试及接口

- `npm test` 运行函件规则、工程、数据库、检索与版式的单元测试。
- `npm run test:letters-workflow` 运行合成资料的起草、同步、复核、导出联调，使用本机模拟模型。
- `npm run test:postgres-rag` 使用配置的 PostgreSQL 实例及临时测试数据库，验证事务、原件归档、向量检索和备份等链路。测试账号需具备创建测试数据库和启用 pgvector 的权限。
- [函件输入字段、状态与接口](LETTERS.md)
