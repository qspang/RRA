# 协议征询函智能体

协议征询函是总台的第四个业务板块，负责工程及协议清单导入、征询事项和附件管理、知识库检索、模型起草、人工复核、Word／Excel／ZIP 导出以及发函与回复登记。支持九类函件，涵盖一般路径、接地极、河道航道、公路、压矿、民航、铁路、地震和军事协调。首次征询只使用本次路径，检索排序前排除多方案和优化调整类参考，并对起草、编辑和导出内容执行措辞校验。

本模块与路径报告共用[提交历史与开发交接记录](../RoadDescription/changesummary.txt)。

## 启动

从仓库根目录进入 `ConsultationLetters`。需要 Node.js 22+ 和 Python 3.10+。Word 导出、Excel 解析和文档提取使用 Python 依赖。

```sh
cd ConsultationLetters
npm ci
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp -n .env.example .env.local
npm run check:setup
```

填写 `.env.local` 的 `TX_ADMIN_USERNAME`、`TX_ADMIN_PASSWORD` 和模型参数。第一次启动创建管理员，以后使用已保存的账号。首次在新机器上运行总台，还需按[路径报告安装说明](../RoadDescription/README.md)创建报告端的 Python 环境。回到 RRA 根目录启动：

```sh
bash RoadDescription/run_all.sh 11079
```

打开 `http://127.0.0.1:11079/workbench/#letters`。工作台登录后直接显示征询函。Node 在回环地址提供业务、账号和用量接口，浏览器经由工作台同源访问。按账号查看 Token 的入口在右上角设置菜单中。受众措辞、标题和对外用语校验在 `dist/letter-rules.mjs` 和 `dist/letters-core.mjs`；专项表格在 Word 中的放置顺序由 `backend/word_layout.py` 决定。

## PostgreSQL 与知识库

可使用有 pgvector 的现有 PostgreSQL 实例，建议为第四个智能体分配独立数据库。也可复制 `database.env.example` 为 `database.env`，填写本机密码后运行：

```sh
docker compose --env-file database.env up -d --wait
```

将 `TX_DATABASE_URL` 写入 `.env.local`。上面的 Docker 示例使用 `postgresql://postgres:<密码>@127.0.0.1:5434/rra_consultation`。密码中的 URL 保留字符需编码。后端初始化功能所需的表和扩展。无数据库连接配置时使用本机文件模式，知识库需连接 PostgreSQL 才能使用。

在「知识与规则」上传有权使用的资料，维护原件、提取文字、适用范围及向量索引，并可按出处核验检索片段。扫描件可先用 OCR 提取和核对文字后再入库。macOS 可用仓库内的归档提取工具。部署者可将独立向量接口配置为 BGE-M3，例如本机 Ollama 或内网兼容服务。默认示例端口是 11434。先启动该服务并备好模型，再启动 Node 后端。切换既有库的向量模型后，运行 `npm run reindex:embedding` 重建索引。正文起草模型和向量模型独立配置。

仓库提供代码、数据库结构、导入导出工具和空白填写模板。工程资料、知识原件、向量库、附件、运行记录和密钥在部署环境中另行配置。使用 `npm run restore:library` 恢复资料时，需自行取得授权的模板库快照和原件目录。数据库备份通过 `npm run backup:database` 执行。可用 `TX_PG_BIN` 指定 `pg_dump` 所在目录。工程附件还需备份存储目录。

## 在 RRA 工作台打开

四个板块的页面与工程切换由仓库根目录的 `Workbench/` 统一装配。维护函件页面从 `../Workbench/modules/letters/index.html`、`page.mjs` 和 `style.css` 开始，目录分工见[总台开发说明](../Workbench/README.md)。账号、数据交接与代理配置见[仓库使用说明](../README.md#统一工作台)。

协议清单的「从路径报告导入」可读取当前工程版本已生成的报告，选择北或南一个方案，把 GIS 重要地物事件及里程导入为征询事项。窗口按维护目录列出单位候选，需要人工勾选事项并填写核对人员；无单位匹配可先留空，手填单位需要管理归属依据。导入保留任务、方案、事件编号和事实文件哈希，不改写原有目录。随后补充专项资料及附件，按既有流程确认清单、起草和审校。前端入口是 `Workbench/modules/letters/report-import.mjs`，空间事实提取在 `RoadDescription/road_description/letter_candidates.py`，单位匹配复用 `backend/letter-resources.mjs`。

## 测试及接口

- `npm test` 运行函件规则、工程、数据库、检索与版式的单元测试。
- `npm run test:letters-workflow` 运行合成资料的起草、同步、复核、导出联调，使用本机模拟模型。
- `npm run test:postgres-rag` 使用配置的 PostgreSQL 实例及临时测试数据库，验证事务、原件归档、向量检索和备份等链路。测试账号需具备创建测试数据库和启用 pgvector 的权限。
- [函件输入字段、状态与接口](LETTERS.md)
