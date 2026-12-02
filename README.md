# 输电线路设计智能体 RRA

RRA 包含一个总台和两个业务模块。四个板块的网页都在 `Workbench/modules/`，路径报告和征询函分别在自己的业务模块生成。克隆一次 RRA 即可取得完整前端。

```text
RRA/
├── Workbench/                 总台
│   ├── dist/                  登录页、侧栏、工程弹窗、用户管理和 Token 面板
│   ├── backend/               账号、会话、权限和模型用量记录
│   ├── shared/                共用的工程状态、报告阅读器和页面模板加载器
│   └── modules/               四个板块的前端源码
│       ├── description/       路径描述
│       ├── comparison/        方案比选
│       ├── compliance/        合规分析
│       └── letters/           协议征询函
├── RoadDescription/           三个路径智能体、GIS 处理、报告 API、Word/PDF 生成
│   ├── report_agents/         按描述、比选、合规分开的智能体
│   ├── roaddata/              本机工程地物和参考资料
│   └── outputs/               报告任务、成稿和发布样例
└── ConsultationLetters/       征询函 API、起草规则、知识库和文书导出
```

各模块的安装、目录和接口说明见[总台前端](Workbench/README.md)、[路径报告](RoadDescription/README.md)和[协议征询函](ConsultationLetters/README.md)。

## 统一工作台

已有依赖和工程数据的本机，从 `/home/ubnutu/sysu/opt_vv` 启动：

```bash
bash RRA/RoadDescription/run_all.sh 11079
```

打开 `http://127.0.0.1:11079/workbench/#overview`。首次登录直接进入工作台。管理员从右上角用户管理入口新建、停用或删除普通账号、重置密码。设置菜单中的「Token 使用量」按账号列出真实模型调用，普通用户可查本人，管理员可查全部账号。征询函工程由登录成员共享，可以在征询函「工程管理」中切换或取消选择。删除工程会移除数据库中的工程记录，可使用同一编号和版本重新导入。三个路径报告板块共用独立的历史任务列表，导入南北 KML 时可选关联一个征询函工程和版本。

从仓库根目录启动可用 `bash RoadDescription/run_all.sh 11079`。脚本先启动 `ConsultationLetters/server.mjs`，等账号接口就绪后再启动报告服务。浏览器通过工作台端口访问页面和业务接口。按 Ctrl+C 可结束本次启动的两个进程。

### 本机配置和换机

先安装 Node.js 22+，在 `ConsultationLetters` 运行 `npm ci`，再按两个模块的 README 配好 Python 和工程数据。第一次可用以下命令创建本机配置；`-n` 会保留已有文件。

```bash
cp -n ConsultationLetters/.env.example ConsultationLetters/.env.local
cp -n RoadDescription/.env.example RoadDescription/.env
cp -n RoadDescription/configs/config.dapu-kml.example.json RoadDescription/configs/config.dapu-kml.json
```

- 征询函读取 `ConsultationLetters/.env.local` 的 `LLM_API_KEY`、`LLM_MODEL`、`LLM_BASE_URL`。首次启动还需填写 `TX_ADMIN_USERNAME` 和 `TX_ADMIN_PASSWORD`。设置页已有的本机模型覆盖值保存在 `.local-data/model-config.json`，留空保存密钥会沿用已有值。
- 三个报告板块最初读取 `RoadDescription/.env` 的 `ROAD_LLM_API_KEY` 和 `ROAD_VLM_API_KEY`，并按 `configs/config.dapu-kml.json` 启用 `llm`、`vlm`。管理员也可在设置菜单的「路径报告模型配置」分别配置、保存并测试文字与图像模型；当前本机使用 `glm-5.3-flash` 和 `https://open.bigmodel.cn/api/paas/v4`。前端保存的覆盖配置写在被 Git 忽略的 `RoadDescription/.secrets/report-models.json`，密钥留空保留原值，之后的任务与问答立即采用新设置。进行中的任务保留提交时的模型配置和凭据快照。
- 以上本机配置、账号数据库、工程地物和用户上传文件均由部署者保管。普通 `git pull` 更新代码与示例，本机凭据不会被空示例替换。换机时需单独交接两个本机环境文件、报告工程配置、GIS 资料、任务及附件。文件模式下停服复制完整的 `ConsultationLetters/.local-data/`，其中 `workspace.pg/` 保存账号、会话、工程目录和用量。配置外置 PostgreSQL 时另需迁移数据库；切换存储模式需先迁移历史记录。
- 浏览器只访问工作台端口。默认账号服务仅监听本机 4328，可用 `RRA_ACCOUNT_PORT` 改内部端口。远程部署需用 HTTPS 反向代理到工作台，转发的 Host 使用本地上游地址，并设置 `RRA_PUBLIC_ORIGIN` 为用户实际访问的 HTTPS 源地址。会话 cookie 使用 Secure、HttpOnly、SameSite=Strict。

换机时一并交接上述 `.secrets/report-models.json`（如果已在网页保存配置）；它不会随普通 `git pull` 被示例覆盖。网页不会返回密钥明文，普通用户不能访问配置与连接测试接口。VLM 连接测试实际发送一张测试图片，模型用量计入当前账号。

## 报告与征询函怎样衔接

上传南北 KML 后，三个报告板块共用该任务的 GIS 事实。需要把 GIS 事项导入征询函时，请在上传表单中选择关联的征询函工程和版本。任务失败、被取消、中断或待复核时，可以使用原 KML 创建新任务重试，保留旧报告和修订。路径描述、方案比选及南北合规分册的正文修改保存后，可从任一报告页生成审校合册；同一段的修改冲突、版本变化和无法对应的段落会明确提示，合并不会静默漏掉修订。

在「协议征询函」的协议清单点击「从路径报告导入」，选择当前工程版本的报告及一个方案。系统读取重要地物事件、里程和行政区代码，通过已维护的单位目录推荐收函单位。人工勾选事项、核对空间关系后加入清单，再按原有流程补资料、起草、复核和导出。没有权威单位目录时可先导入待补事项，不会根据地名编造收函单位；这一过程也不会覆盖目录中原有的空间关系。已导入同一任务同一事项会自动排除。不同任务之间是否为同一事项，仍需人工核对。

## 按板块协同开发

| 负责板块 | 页面目录（相对 RRA 根目录） | 生成内容与业务规则 |
| --- | --- | --- |
| 路径描述 · 3.3.1、3.3.2 | `Workbench/modules/description/` | `RoadDescription/report_agents/route_description/`；走向、地物叙述和排版还涉及 `RoadDescription/road_description/` 下的 `narrative.py`、`chapter_template.py` 和 `document.py`。 |
| 方案比选 · 3.3、3.3.3 | `Workbench/modules/comparison/` | `RoadDescription/report_agents/route_comparison/` 维护指标、比较表和结论。 |
| 路径合规 · 3.4.8 至 3.4.11、3.5 | `Workbench/modules/compliance/` | `RoadDescription/report_agents/route_compliance/` 维护专题核查、证据和配图。 |
| 协议征询函 | `Workbench/modules/letters/` | `ConsultationLetters/dist/letter-rules.mjs` 维护行文规则，`ConsultationLetters/backend/` 负责起草和导出。 |

改页面布局、交互、样式，分别编辑所属目录的 `index.html`、`page.mjs`、`style.css`。例如，调整比选页的地图位置只需改 `Workbench/modules/comparison/index.html`，保存后刷新 `/workbench/#comparison` 即可。影响多页的改动按职责归到以下位置：

- **导航与账号**：导航和工程弹窗在 `Workbench/dist/app.mjs`，账号面板在 `Workbench/dist/session-ui.mjs`。权限校验和 Token 记账在 `Workbench/backend/`，由 Node 服务提供接口。
- **工程与报告**：工程目录和同步在 `Workbench/shared/projects/`，三个报告页共用的 KML 导入、任务切换、阅读与段落审校在 `Workbench/shared/reports/`。GIS 量算和文档组件在 `RoadDescription/report_agents/common/`。

各负责人克隆同一个 RRA 仓库，在自己的分支开发。三个顶层目录共用仓库根目录的 `.git`。推送分支需要仓库写权限，并使用各自的 GitHub 账号认证。

### 从克隆到合并

下面以方案比选为例。路径描述、合规负责人可分别取分支名 `feature/route-description` 和 `feature/route-compliance`。

```bash
git clone https://github.com/qspang/RRA.git
cd RRA
git switch -c feature/route-comparison
```

完成修改后，从仓库根目录运行以下命令。先在 `RoadDescription/changesummary.txt` 的「工程交接」记下本次改动和验证结果，再刷新其中的 Git 历史。如果还修改了测试或共享组件，一并按实际文件名暂存。

```bash
python3 RoadDescription/tools/update_changesummary.py
git add Workbench/modules/comparison/ RoadDescription/report_agents/route_comparison/ RoadDescription/changesummary.txt
git diff --cached --stat
git commit -m "完善南北方案比选指标"
git push -u origin feature/route-comparison
```

在 GitHub 上从功能分支向 `main` 创建 Pull Request。PR 合并后，其他同事可在保存好手头工作后运行 `git switch main` 和 `git pull --ff-only origin main`，从更新后的 `main` 开下一条任务分支。提交与同步历史见[工程交接记录](RoadDescription/changesummary.txt)。

### 换电脑时交接什么

| 需要做什么 | 要交接或配置的内容 |
| --- | --- |
| 参与代码开发 | 仓库地址、访问权限和约定的分支。已提交并推送的代码可以直接克隆。 |
| 用同一工程生成报告 | 按清单交接 GIS 数据和参考资料，并配套提供 `RoadDescription/outputs/kml_seed/map.json`、`map.raw.json.gz` 两份地图快照。新机器按示例创建本地配置、设置自己的模型凭据，并安装 Python 环境和 LibreOffice。[工程数据清单](RoadDescription/roaddata/README.md) |
| 联调前端或规划器 | 工作台随 RRA 仓库交付。用起终点重新求解时，需在本机或接口可达的机器上启动独立的 `opt_v56` 规划服务。已有南北 KML 时，可用对应的本地地图快照生成报告。[工作台部署](RoadDescription/README.md) |

如果通过移动硬盘交接，完整复制包含隐藏目录 `.git` 的 `RRA/` 可以保留提交历史和远端配置。复制前在源机用 `git status -sb` 确认未提交改动，并单独处理 `.secrets/`、`.env` 和本机配置：文件复制工具也会拷走被 Git 忽略的内容。接收人在副本中用 `git remote -v`、`git status -sb` 核对仓库，再重建本机运行环境。
