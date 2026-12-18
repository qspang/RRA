# RoadDescription：输电线路报告生成

读取路径规划结果和底层 GIS 地物，生成路径描述、路径方案比选及合规分析 Word/PDF。三个 Agent 独立放在 `report_agents/` 的子目录中，通过注册表装配；`road_description/` 提供规划接口、地图取证、事实提取、模型调用和文档生成能力。

新同事从仓库根目录的[按板块协同开发指南](../README.md#按板块协同开发)开始，里面列有任务分工、分支命名、PR 流程和换机交接要求。本机工作目录、历次合并及验证结果见[提交历史与工程交接记录](changesummary.txt)。

**当前个人负责的章节仅为 3.3.1、3.3.2。** 比选、合规插件保留为可选能力，不扩大个人交付范围。

| Agent | 独立目录 | 章节与职责 |
| --- | --- | --- |
| 路径描述 `route_description` | [说明](report_agents/route_description/README.md) | 3.3.1 推荐方案路径，按沿线地点、折向、避让和主要跨越组织正文 |
| 方案比选 `route_comparison` | [说明](report_agents/route_comparison/README.md) | 3.3 总体方案、3.3.1 推荐方案路径、3.3.2 综合技术经济比较 |
| 路径合规 `route_compliance` | [说明](report_agents/route_compliance/README.md) | 3.4.8—3.4.11、3.5；地物关系、专项资料及停电相关分析 |

`report_agents/assembly.py` 负责合成完整章节，不是第四个 Agent。当前是确定的工具流程结合 LLM 叙述与 VLM 审阅；模型不自行替代 GIS 测量、工程审批或任意决定工具调用顺序。

## 查看结果

本机最近完成的工作台合册见 `outputs/最近成稿/完整报告.pdf`，同目录有 Word、描述、比选与推荐方案合规分册。该目录是共享的便捷入口，审阅未通过的任务只发布至自己的任务目录。交接某个案例时，请使用 `outputs/workbench_jobs/<任务编号>/成稿/` 下的实际文件，其他案例或后续重试不会改写这份成果。网页顶部可直接打开合册、下载 Word，或展开「在线阅读合册」。历史任务按日期、项目名和状态切换。目录和旧实验复现命令见[输出目录说明](outputs/README.md)。

[仓库样例 PDF](outputs/latest/大埔南北候选路径综合分析.pdf) · [Word](outputs/latest/大埔南北候选路径综合分析.docx) · [案例说明](outputs/latest/README.md)

仓库仅保留这一套 13 页大埔 KML 合成样例。普通乡道的细碎事件不逐项铺满正文；`report_style: "reference"` 按参考章节选取主要对象和代表性截图，完整事件留在运行产生的 JSON/CSV 中。

### 对外报告用语

路径描述、比选、合规和合册共用 `road_description/terminology.py`。正文、标题、图注和表格直接说明工程事实、资料范围和设计依据。例如，停电计划未提供时写“停电范围及施工时段以调度部门批复为准”。已有冲突、实测数值、反对意见和审批状态必须保留，未知数量不得填零。

内部审阅意见和资料缺项留在任务日志、`quality_review.json` 和各智能体的资料清单中。工作台保存改文、导出修订版和合册时会校验用语。遇到外部资料含内部批注，先核对并修改原文，系统不会自动删去可能影响结论的整句话。地图与地形剖面的程序注记在绘图时检查，外部图片内嵌文字由启用的视觉模型随页检查。下载文件统一使用正式名称，旧案例的原始文件路径继续兼容。

## 先选入口

| 手上有什么 | 从哪里开始 | 需要运行的服务 |
| --- | --- | --- |
| 只想看成品 | 打开上面的 13 页 PDF 或 Word | 直接阅读文件 |
| 已有多条线路 KML 或 JSON | 在工作台选择工程并点「导入多方案」，生成路径描述、比选、推荐方案合规分册及合册 | 单端口工作台；需要本地地图快照。重新求解路线时才需要规划器 |
| 只有起终点，希望计算两条路线 | 按下文“先启动路径规划系统”运行 `opt_v56`，再用本仓库的 `--plan` 入口 | 规划后端 + 报告生成端 |
| 想改某一章、换底图或调整网页 | 按下方目录表找到对应插件、数据配置或前端模块 | 取决于开发内容 |

## KML 工作台：从克隆到第一次出报告

**已有部署**可从本机的 `/home/ubnutu/sysu/opt_vv` 启动统一登录工作台及四个业务板块。新机器使用联合入口前，还需按[征询函部署说明](../ConsultationLetters/README.md)安装该模块依赖。

```bash
bash RRA/RoadDescription/run_all.sh 11079
```

若终端已在仓库根目录，命令为 `bash RoadDescription/run_all.sh 11079`。旧命令 `bash RoadDescription/run.sh 11079` 也会启动同一个账号服务。

路径报告默认使用 `RoadDescription/.venv/bin/python`。已有独立 Python 环境时，可在启动命令前设置 `RRA_REPORT_PYTHON=/绝对路径/bin/python`。该环境须已安装 `RoadDescription/requirements.txt`；生成报告的子进程会沿用同一解释器。

打开 `http://127.0.0.1:11079/workbench/#description`。同一端口的 `/` 根页面进入登录与项目总览，`/workbench/#comparison` 与 `/workbench/#compliance` 分别进入比选与合规页。

**新机器**先按仓库根目录 README 安装征询函的 Node 依赖并配置初始管理员。从准备存放项目的位置执行：

```bash
git clone https://github.com/qspang/RRA.git
cd RRA/RoadDescription
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp -n configs/config.dapu-kml.example.json configs/config.dapu-kml.json
cp -n .env.example .env
```

1. 按[工程数据放置清单](roaddata/README.md)放齐预处理包、DEM、行政区、补充地物及参考 PDF。另向工程维护方领取**同一工程的两份地图快照**，按公开模板放在 `outputs/kml_seed/map.json` 和 `outputs/kml_seed/map.raw.json.gz`。如果使用已有配置，以其中 `output_dir` 指向的目录为准。
2. 安装 LibreOffice，让 `soffice` 可执行，或按 `tools/prepare_office.py` 准备本地渲染环境。公开 KML 模板默认 `use_satellite: false`，按本地地物绘制矢量专题图。若改为 `true`，浏览器卫星底图模式还依赖可访问的规划地图页面、底图授权和本机 Chrome，当前适配器使用 `/usr/bin/google-chrome`。
3. 编辑 **`configs/config.dapu-kml.json`** 的 `llm` 和 `vlm`，填写兼容服务的 `api_base`、`model_id` 并启用 `enabled`。将凭据放入本地 `.env` 的 `ROAD_LLM_API_KEY` 和 `ROAD_VLM_API_KEY`，或设置同名环境变量。工作台的「智能审校」及文字问答使用这里的 LLM，选图提问使用 VLM。
4. 仍在 `RRA/RoadDescription` 下，执行以下命令。深度预检检查 GIS 图层、两份 KML 地图快照和已配置的案例章节配图。

```bash
.venv/bin/python tools/check_setup.py --config configs/config.dapu-kml.json --deep
bash run.sh 11079
```

在顶部「工程管理」选择工程，到任一报告页点「导入多方案」，填写案例名称并选取 2–6 份线路文件。支持混选 KML、JSON 和 GeoJSON，按上传顺序编排章节，以文件名（不含扩展名）命名各方案，同一案例中名称须唯一。每份文件限一条连续的 WGS84 经纬度 LineString，最大 2 MB、10,000 个顶点。JSON 支持 LineString、含该几何的 Feature、单要素 FeatureCollection，或仅含 coordinates 的对象，例如 `{"type":"LineString","coordinates":[[116.50,24.35],[116.51,24.36]]}`（仅为格式示例）。工程征询资料 JSON 通过工程管理导入。系统统一线路方向，核对对应端点相距不超过 1 米，并检验线路落在已配置地图快照内。允许具名方案线位重合，比选正文标明重合关系。大埔案例选用 `roaddata/source/大埔候选路径/北方案.kml` 和 `南方案.kml`；在其他目录选择文件也可以。

要在另一台机器复现本次大埔报告，还需随 GIS 交接 `roaddata/cases/dapu/`。其中已整理地图快照、KML 来源记录和原初设对照材料。按 roaddata 清单放置并启用章节补充资料后，可用原始 KML 重新计算。普通新项目可直接上传覆盖范围内的一组路线。若不用在线底图，设置 `use_satellite: false`，有完整地图快照即可离线完成 GIS 分析，模型仍需网络。详见[工程数据放置清单](roaddata/README.md)。

要验证模型实际参与，查看任务 `output/narrative.json` 中南、北方案的 `mode` 和 `usage`，以及 `output/agents/` 下两个插件的 `result.json`。3.3.1 的走向段均由模型撰写并通过校验时记录 `llm_authored`。原有比选结论、合规组句和历史描述任务仍可见 `llm_constrained`。文档生成成功也可能用了模板回退，实际模型、请求状态和审阅调用可查同一任务的 `output/model_calls.json`。

## 仓库目录与开发分工

下表路径均相对于 `RoadDescription/`。右栏给出修改需求对应的入口，便于三人分别维护插件。

| 目录或文件 | 内容与开发入口 |
| --- | --- |
| `run_all.sh`、`run.sh` | 联合启动入口为 `run_all.sh`，旧入口 `run.sh` 也会启动账号服务。读取 `configs/config.dapu-kml.json`，任务根目录为 `outputs/workbench_jobs/`。 |
| `configs/`、`.env.example` | 三种公开配置模板，分别用于 KML 工作台、起终点规划、仅路径描述。复制为本地配置后调整路径和模型；凭据变量名见环境模板。 |
| `road_description/` | 共享流水线。确认路线来源看 `planner.py`、`automatic_routes.py`；地物及行政里程看 `facts.py`、`administration.py`；底图和画图看 `map_snapshot.py`、`figures.py`；模型和审阅看 `model_runtime.py`、`quality_review.py`。总入口为 `pipeline.py`。 |
| `report_agents/route_description/` | **路径描述负责人**从 `agent.py` 进入。地物和段落顺序见 `road_description/route_story.py`，撰写及退回修改见 `route_writer.py`，总入口见 `narrative.py`，Word 排版见 `document.py`。 |
| `report_agents/route_comparison/` | **比选负责人**修改 `agent.py`。维护各方案指标、推荐依据和 3.3.2 比较表，3.3.1 复用公共描述逻辑。 |
| `report_agents/route_compliance/` | **合规负责人**修改 `agent.py`。主要跨越、停电、拆迁、林木、生态和协议按方案核查；场景配图与高程断面另见 `reference_scenes.py`、`profiles.py`。 |
| `report_agents/common/` | 各插件共享的上下文、GIS 测量、专题资料、证据核查和文档组件。新增跨插件通用的测量口径优先在此维护。 |
| `report_agents/` 顶层 | `registry.py` 注册插件，`runner.py` 调度，`assembly.py` 合册，`delivery.py` 整理交付清单；两个 `*.example.json` 演示补充调查记录和素材格式。 |
| `../Workbench/modules/` | `description/`、`comparison/`、`compliance/` 分别维护三个路径页面的 HTML、JS、CSS。KML 导入、任务切换和共用阅读器在 `../Workbench/shared/reports/`。 |
| `../Workbench/` | 当前四板块共用的登录界面、工程管理、账号与用量。业务页面由对应模块维护。 |
| `road_description/service.html`、`service.py` | 坐标规划表单（`/coordinates`）、任务队列、运行状态、取消及下载。KML 上传和工作台资源路由在 `workbench_api.py`，正文读取、模型改写、版本校验与导出在 `workbench_document.py`。 |
| `roaddata/` | 报告实际读取的本地工程资料，交接结构见下表和独立数据 README。 |
| `templates/`、`assets/` | Word 模板 `route_description_v1.docx` 和页眉图像素材。改报告版式从这里和文档渲染代码入手。 |
| `outputs/` | 最近成稿、固定发布样例、工作台任务和历史归档的入口见[目录索引](outputs/README.md)。 |
| `tools/` | 环境预检 `check_setup.py`、Office 准备、数据/交付审计、用量统计及前端挂载工具 `connect_workbench.py`。 |
| `tests/` | GIS 事实、行政里程、工程导入、模型适配、章节生成及交付回归测试。 |
| `docs/` | 开发交接、资料缺口、验证记录及发布清单。先读 [DEVELOPMENT.md](docs/DEVELOPMENT.md) 和 [REQUIRED_INPUTS.md](docs/REQUIRED_INPUTS.md)。 |
| 本地辅助目录 | `.venv/` 是 Python 环境，`.tools/` 存本地 Office 等工具，`.secrets/` 可存独立凭据文件，`local_archive/` 存历史资料；均由本机维护。 |

## roaddata 放置速查

| 相对位置 | 放什么 | 谁使用 |
| --- | --- | --- |
| `roaddata/preprocessed/` | 原样复制同一次预处理的 `manifest.json` 和 `m0/` 至 `m3/`。manifest 应直接在此目录第一层。 | 地物标准化、坐标变换、约束与风冰区、规则解释。 |
| `roaddata/admin/guangdong_adm.gdb/` | 将行政区 7z 解压到这个目录，数据库成员文件直接位于 `.gdb/` 内。 | 县、镇、村属地、各段里程和跨越位置。 |
| `roaddata/dem/terrain.tif` | 带坐标系和有效高程的 GeoTIFF。 | 高程采样、地形指标和可选断面。 |
| `roaddata/source/side_roads.gdb/`、`roaddata/source/ecology.gdb/` | 两套完整 FileGDB，保留原图层名称。 | 补充道路、生态红线、水源保护区、自然保护区核查。 |
| `roaddata/source/大埔候选路径/` | 本机归档两份候选 KML 和梅州村界 Shapefile 的成套成员文件。 | KML 供网页上传；随包村界用于案例对照，默认行政区量算从上面的行政 GDB 读取。 |
| `roaddata/reference/大埔章节3.pdf` | 经授权取得的参考章节原稿。 | 提取页眉、核对章节和版式。 |
| `roaddata/materials/`、`roaddata/planner_evidence/` | 可选的现场照片、协议、专业调查和规划规则实现快照。 | 通过配置显式引用，调查资料需绑定相应路线。 |

**另需交接的地图快照放在 `outputs/kml_seed/`**（公开 KML 模板默认）。`roaddata/` 描述地物在哪里，`map.json` 和 `map.raw.json.gz` 记录本次规划地图的边界、坐标偏移、版本与地图对象。两者须对应同一工程。发布用的 PDF 和 Word 放在 `outputs/latest/`，不能代替这两份快照。

## 从输入到页面和报告

1. 工作台选择工程并上传同一案例的各方案线路，后端按任务建立目录，保存原文件与来源记录。
2. 共享流水线将路线投影到工程坐标，叠加行政区、道路、电力线、河流和敏感区，形成 `route_facts.json` 和跨越事件表。智能体用这些事实组织叙述和图表。
3. 三个插件生成单册，再按章节合成全册。以 `outputs/workbench_jobs/<任务ID>/` 为起点，`job.json` 查状态，`output/workflow.log` 查日志，`output/route1/`、`output/route2/` 等查导入记录（历史双方案为 `upper/`、`lower/`）。路径描述 Word/PDF 在 `output/` 顶层，比选在 `output/agents/route_comparison/`，推荐方案合规在 `output/agents/route_compliance/<方案ID>/`，综合报告在 `output/agents/assembly/`。
4. 报告页读取 Word 中的章节、表格和内嵌图件，在 HTML 中显示。人工编辑或采用模型建议后，修订按单册和原稿哈希保存在任务的 `revisions/`，可单独导出审校版 Word/PDF，也可将描述、比选、推荐方案合规的正文修订合入审校合册。GIS 工程量、图件和表格沿用该次生成的版本。
5. 征询函页可从当前工程版本的报告导入一个方案的 GIS 征询事项，按县区代码和地物等条件匹配已维护的单位目录，经人工核对加入协议清单。不会自动确认审批结论或虚构管理单位。

## 开发和交接入口

- [各文件职责、三个 Agent 分工及依赖关系](docs/DEVELOPMENT.md)
- [roaddata 数据放置说明](roaddata/README.md)
- [尚需提供的资料与外部依赖](docs/REQUIRED_INPUTS.md)

## 从起终点重新规划需要哪些东西

**本仓库只有报告生成端，不包含路径规划系统。首次从起终点生成报告，必须另外取得并启动兼容的路径规划系统（当前对接 `opt_v56`）。只 clone 本仓库、填写 API 或放好地物数据，都不能替代路径规划后端。**

| 必需项 | 从哪里取得/如何准备 | 本仓库是否提供 |
| --- | --- | --- |
| 路径规划系统 | 向系统维护方取得完整 `opt_v56` 源码/匹配部署包及其接口文档；包含 `serve.py`、`algorithm/`、`tools/run_local.sh`、运行配置和依赖文件 | 不提供，需单独交接；本仓库没有拉取或自动安装该系统 |
| 规划运行环境 | 按后端 `environment.yml` 或对应部署包安装；源码启动使用 Python 3.11、Flask/Waitress及GIS/数值计算依赖 | 不提供，不能拿报告端 requirements 代替后端环境 |
| 同版本预处理数据 | 取得完整的预处理输出，包括 manifest、地物、规则、工作区和约束；供后端与报告端读取同一版本 | 不提供，放置方法见 roaddata 说明 |
| 报告补充数据与参考原稿 | DEM、补充GDB、参考PDF；正式资料另含照片/行政边界/专项调查等 | 仅提供说明与格式示例，不提供私有源数据 |
| 报告运行环境 | 下文安装本仓库 requirements；模型调用需要网络与额度 | 提供依赖清单，不提供已安装环境 |
| Word转PDF环境 | LibreOffice、目标中文/西文字体 | 提供可选准备脚本，不提供 Office 安装目录或商业字体 |
| LLM/VLM接入 | 自行提供兼容接口地址、模型ID和密钥；VLM需支持图像 | 不提供真实账户和密钥 |
| 卫星底图（使用时） | 后端地图授权、联网条件、Playwright Chromium及系统浏览器依赖 | 不提供第三方授权；不用卫星时可设 use_satellite=false 使用矢量图 |

首次运行不能直接执行独立 Agent 命令：它们需要已经归档的地图和两条路线响应。本仓库的 `outputs/latest/` 只有展示报告，**不是路线重放数据包**。新机器先按下面顺序执行一次 `--plan`，或者由维护方另行交接完整且版本匹配的历史响应与地图包。

建议放置为两个独立工程：

```text
workspace/
├── opt_v56/                     单独取得的路径规划系统，不属于本次仓库
└── RRA/
    └── RoadDescription/        本仓库报告端
        ├── configs/
        ├── roaddata/           单独取得的数据包
        └── ...
```

目录不必固定相邻；二者通过 HTTP 通信，报告端不 import 外部规划工程。报告端同时需要可读取的本地GIS数据。若规划服务已由团队部署到其他机器，可不在本机再启动一份，但必须配置可访问地址并取得与该服务匹配的数据包；`127.0.0.1` 只指当前所在主机/容器。

## 安装报告端与放置数据

以下命令均在 `RoadDescription` 目录执行。本次验证使用 Python 3.12；`requirements-lock.txt` 记录已验证环境，`requirements.txt` 提供兼容范围。

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
python -m report_agents --list
cp configs/config.example.json configs/config.local.json
cp .env.example .env
```

生成 PDF 需要 LibreOffice（可执行文件 `soffice` 或 `libreoffice`）；亦可参看 `tools/prepare_office.py` 和 `tools/soffice_local.sh` 的 Linux 本地安装方案。安装所需中文字体和 Times New Roman；字体缺失时替代字体会影响版式。`templates/` 与 `assets/` 是生成文档需要的模板和参考页眉素材，应一起保留；正式交付前按项目替换页眉单位信息。

编辑 `configs/config.local.json`：

- `planner_url`：独立部署的 `opt_v56` 服务地址，默认本机 5000。该服务不包含在本目录内。
- `dataset`：与规划响应匹配的预处理目录，包含 `m1/standardized_features.gpkg`、规则及配套地图数据。统一放在 `roaddata/preprocessed/`。源 GDB、DEM 和预处理数据不随仓库发布，具体结构见 [数据放置说明](roaddata/README.md)。
- `start` / `end`：规划系统的局部平面坐标，必须落在当前工程范围；示例值只是测试坐标，不是通用经纬度。
- `reference_pdf`：自行放置有权使用的参考章节 PDF；原始甲方 PDF 不发布；统一放在 `roaddata/reference/大埔章节3.pdf`。
- `agents.dem_path`、`supplemental_layers`、`admin_boundary`：广东工程将 `guangdong_adm.gdb.7z` 解压到 `roaddata/admin/guangdong_adm.gdb/`，使用示例中的 `admin_profile` 即可按县、镇、村提取里程；按项目配置 DEM 和补充地物；不能用空值推断实际不存在地物。
- `llm` / `vlm`：填写 `api_base`、`model_id` 并开启 `enabled`；密钥填 `.env` 中对应变量，配置通过 `credential_file` 读取。也可直接设置环境变量。并发上限示例为 15。
- `output_dir`、`agents.output_dir`：本地输出目录；不要指向发布样例 `outputs/latest`。

示例默认关闭模型，便于先检查配置；关闭或调用失败时可能走模板回退，不代表已完成真实 LLM/VLM 验收。配置统一放在 `configs/`；通过 `project_root: ".."` 指定项目根目录，数据、模板、凭据及输出均相对项目根目录解析。

管理员还可从工作台设置菜单进入「路径报告模型配置」，分别填写 LLM/VLM 地址、模型、密钥、并发和输出上限。保存后覆盖本机工程配置中的模型参数，后续任务与问答立即使用；地物、地图快照等配置仍由工程文件管理。覆盖值保存在忽略的 `.secrets/report-models.json`，权限为仅当前用户读写，原始 `.env` 和工程配置不变。密钥留空保留原值，显式勾选清除才删除；同名进程环境变量仍按既有规则优先读取。运行中的任务使用提交时保存的 `.model-credentials.json` 私有快照，该文件位于任务目录内、公开 `output/` 之外。换机应单独交接这些私有文件，普通 Git 更新不会把它们清空。连接测试实际调用文字/图像模型，并记入账号用量。

## API在哪里配置

真实 API 地址、模型配置和密钥均不提交。`configs/config.example.json` / `configs/config.description.example.json` 的 `api_base`、`model_id` 留空；复制为忽略的 `configs/config.local.json` 后填写：

| 服务 | 配置位置 | 凭据位置 |
| --- | --- | --- |
| 路径规划 | `configs/config.local.json` 的 `planner_url` | 环境变量 `ROAD_PLANNER_TOKEN`（若后端启用鉴权） |
| LLM | 同一文件 `llm.api_base`、`llm.model_id`、`llm.enabled` | `.env` 的 `ROAD_LLM_API_KEY` 或同名环境变量 |
| VLM | 同一文件 `vlm.api_base`、`vlm.model_id`、`vlm.enabled` | `.env` 的 `ROAD_VLM_API_KEY` 或同名环境变量 |

当前模型适配调用 OpenAI兼容的 `/chat/completions` 接口；VLM需要支持图像输入，配置URL不能随意填写成另一种协议。模型设置 `credential_file: ".env"` 才会读取该文件，系统不会自动载入所有 .env 变量。规划 token 只读取进程环境，填写 .env 后仍需自行导出。不要把密钥写在 Python、README、示例或命令行参数里。底图授权在外部规划系统中配置。

先完成 [数据目录](roaddata/README.md) 的放置，再预检：

```bash
python tools/check_setup.py --config configs/config.local.json --deep
```

`error` 需修复，`warning` 表示能力缺失或主动关闭；预检不访问模型、不产生模型费用，也不替代真实接口联调。

## 先启动路径规划系统（终端 A）

以下命令在**另行取得的 opt_v56 目录**执行，不是在 RoadDescription 中执行。先按[数据目录说明](roaddata/README.md)放好完整数据。首次源码安装可依据该后端的 environment.yml 创建环境；如果维护方已提供可用环境/容器包，则使用对应部署说明，不重复覆盖已有环境：

```bash
cd /path/to/workspace/opt_v56
# 首次安装；environment.yml 来自 opt_v56，不是本仓库
conda env create -f environment.yml
conda activate route_opt
```

本机已有 `route_opt` 时只需激活。规划端与报告端建议分别使用自己的环境，避免 GIS 库版本冲突。后端环境包含 Flask、Waitress、NumPy、SciPy、Shapely、GeoPandas、Rasterio、Pyogrio 等；原生加速组件是否具备及兼容性由后端部署包决定，`run_local.sh` 会检查环境并尝试可选内核构建，不能承诺仅安装报告端依赖就有相同性能。容器/离线部署按后端随包的 `deploy/README_CURRENT.md` 或对应版本部署说明执行。

激活规划端环境后启动。把 `/path/to/workspace` 替换为实际位置；`PREPROCESS_MANIFEST` 指向**含 manifest.json 的目录**，不要指向 JSON 文件，也不要留用脚本内旧机器的默认数据目录：

```bash
export PREPROCESS_MANIFEST="/path/to/workspace/RRA/RoadDescription/roaddata/preprocessed"
export APP_HOST=127.0.0.1
export APP_PORT=5000
export ROUTE_LOCAL_CPU_AFFINITY=inherit
mkdir -p logs
bash tools/run_local.sh > logs/route_planner.log 2>&1
```

这是前台服务，终端需要保持运行；Ctrl+C 会停止。启动时加载地图/预热可能需要时间，可在另一终端 `tail -f /path/to/workspace/opt_v56/logs/route_planner.log` 查看日志。后端也可以读取自己的预处理目录，但其数据必须与报告端 `dataset` 内容一致，不能仅因为文件名相同就当作同版本。

如需沿用 CPU 绑定形式，可把最后一行改为 `taskset -c <本机可用CPU列表> bash tools/run_local.sh > logs/route_planner.log 2>&1`。先用 `taskset -pc $$` 查看当前允许的CPU；不要把其他机器的 `2,4,12,14` 原样照搬。`ROUTE_LOCAL_CPU_AFFINITY=inherit` 表示保留外层绑定，避免后端本地 `.route-local-cpu-affinity` 覆盖它。

不要使用 `run_local.sh --sample` 来验收本报告：报告适配要求真实预处理地图及坐标元数据，人工示例地图无法替代工程地物。后端需有运行缓存、工作区和日志目录的写权限；数据加载、并发规划所需内存/CPU随工程变化，本仓库尚未给出跨机器的最低硬件指标。

## 检查规划接口，再运行报告端（终端 B）

终端 A 的后端持续运行，在终端 B 检查：

```bash
curl -fsS http://127.0.0.1:5000/api/health
curl -fsS http://127.0.0.1:5000/api/map/meta
```

健康接口正常不等于数据已匹配；还需确认地图元数据属于本次工程。报告适配器使用 `GET /api/map`（懒加载时继续请求 `/api/map/features`）、`POST /api/plan`、`GET /api/plan/progress` 和取消接口 `/api/plan/cancel`，自动控制点检查还用到 `/api/validate_constraint_point`。旧版/不同系统接口不兼容时，需维护方提供对应版本或修改 `road_description/planner.py`，不能只改URL。详细接口文档应与后端的 `接口文档集/` 一起交接。

若后端启用鉴权，上述 curl 需按后端要求添加鉴权头，报告进程设置 `ROAD_PLANNER_TOKEN`；此变量不由报告的 `.env` 自动导入。不要将真实token提交到仓库。底图授权在 **opt_v56 自己的 .env/部署配置** 中设置（当前后端支持 `TIANDITU_TK`）；它与报告端 LLM/VLM 的凭据文件不是同一个用途。

随后进入报告端并激活其环境：

```bash
cd /path/to/workspace/RRA/RoadDescription
source .venv/bin/activate
python tools/check_setup.py --config configs/config.local.json --deep
python -m road_description --config configs/config.local.json --plan
```

这里的 `.venv` 和 `configs/config.local.json` 应已按前文创建，并填写模型和数据配置。规划后端5000与报告服务5010是**两个不同服务**：命令行生成只需要规划后端，不必启动5010；要使用报告网页/API时，再启动下文的5010服务。5010服务不会替你启动5000。

## 运行三个 Agent

完成上述规划服务启动与数据检查后，完整命令行入口为：

```bash
python -m road_description --config configs/config.local.json --plan
```

示例启用自动生成两条候选路线：对同一起终点采用不同控制点多次调用规划接口，再校验差异和可行性。规划系统单次返回一路径，并不保证自动获得两个可接受方案；失败不能靠复制路线凑数。正式南北方案仍需业务确认。

首次成功运行后，复用该次输出目录的地图和路线响应，可使用自动生成的 resolved 配置重跑；具体配置路径见运行日志。也可以在配置中显式填写已归档方案 ID。插件独立调用依赖已经存在且匹配的地图、两条路线响应：

```bash
python -m report_agents --config configs/config.local.resolved.json --agents route_description
python -m report_agents --config configs/config.local.resolved.json --agents route_comparison
python -m report_agents --config configs/config.local.resolved.json --agents route_compliance
```

上面的 resolved 文件名以实际日志为准。仅做个人负责章节时，用 `configs/config.description.example.json` 创建configs/ 本地配置，再运行完整入口；它只启用路径描述插件、关闭合成，输出 3.3.1、3.3.2。

## 历史规划案例：通过控制点复现两方案

本节对应 2026 年 10 月的控制点规划案例；当前展示的 13 页案例使用外部 KML，导入步骤见上方 KML 工作台说明。下列规划参数来自其实际归档的 `upper/request.json`、`lower/request.json` 和返回的 `replay_request`，不是另选的一组演示点。

**起终点不是启动 opt_v56 服务时的参数，而是在服务启动后提交给规划接口的请求参数。** 后端按前文加载正确数据并保持运行；报告端以同一起终点、两个不同控制点分别调用两次 `POST /api/plan`，每次 `scheme_count=1`，再组合成北/南方案。

| 参数 | 北方案 upper | 南方案 lower |
| --- | --- | --- |
| 起点 `(x,y)` | `(3000,11000)` | `(3000,11000)` |
| 终点 `(x,y)` | `(18000,5000)` | `(18000,5000)` |
| 必经控制点 `(x,y)` | `(11000,9200)` | `(10000,6800)` |
| 控制点容差 | 100 米 | 100 米 |
| coarse_cell_size / fine_cell_size | 100 / 100 米 | 100 / 100 米 |
| scheme_count | 1 | 1 |
| pause_after_coarse_review | false | false |
| 历史路线长度 | 16651.503511678377 米 | 16716.684803536253 米 |
| 原始控制点标识 | auto_1 | auto_2 |

这些数值是当前工程的**局部平面坐标（米）**，不是经纬度。原始投影坐标系为 `EPSG:4548`，地图偏移为 `[-420005.277721959, -2683880.5435293745]`，约定 `局部坐标 = 投影坐标 + offset`。换工程或坐标系后不能直接照用。原案例终点涉及生态红线，部分跨越亦需专业复核；这是用于检验报告覆盖能力的案例，不是批准施工的推荐路线。

### 方式一：按原控制点重新规划并生成报告

先完成上文的后端启动、数据和报告环境准备。在 RoadDescription 根目录执行下列代码，生成**不提交 Git**的本地案例配置。已有 `configs/config.local.json` 时沿用其中的模型、渲染器和数据配置，否则从公开示例生成后还要自行填好这些项：

```python
# 保存为临时脚本执行，或在项目根目录的 Python 交互环境执行。
import json
from pathlib import Path

base = Path("configs/config.local.json")
if not base.exists():
    base = Path("configs/config.example.json")
cfg = json.loads(base.read_text(encoding="utf-8"))
cfg.update(
    project_root="..",
    project_title="路径方案及合规分析（参考章节精简版）",
    start_name="多场景测试起点", end_name="多场景测试终点",
    voltage_kv=500,
    start=[3000, 11000], end=[18000, 5000],
    request={
        "coarse_cell_size": 100, "fine_cell_size": 100,
        "scheme_count": 1,
        "solver_options": {"pause_after_coarse_review": False}
    },
    schemes=[
        {"id": "upper", "waypoint": [11000, 9200]},
        {"id": "lower", "waypoint": [10000, 6800]}
    ],
    route_generation={"enabled": False},
    report_style="reference",
    output_dir="outputs/case_reproduce/report"
)
cfg.setdefault("agents", {}).update(
    enabled=["route_description", "route_comparison", "route_compliance"],
    output_dir="outputs/case_reproduce/report/agents",
    route_compliance={"scheme_id": None, "max_crossing_figures": None,
                      "include_dem_profiles": False},
    assembly={"enabled": True, "scheme_id": None,
              "include_candidate_books": False}
)
target = Path("configs/config.case-reproduce.json")
if target.exists():
    raise FileExistsError("案例配置已存在，请检查后修改，避免覆盖本地设置")
target.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
print(target)
```

然后检查配置并发起规划：

```bash
python tools/check_setup.py --config configs/config.case-reproduce.json --deep
python -m road_description --config configs/config.case-reproduce.json --plan
```

`route_generation.enabled=false` 是关键：固定使用这里的两个控制点，不再次自动筛选。流水线会把每个 `waypoint` 转成 `must_pass_points`，容差固定为100米；新控制点ID分别为 upper/lower，原请求为 auto_1/auto_2，这只是标识变化。`plan_run_id` 每次新建，不复用原任务ID。输出的每个方案目录会保留新的 request/response，方便对照。

底图、模型、审阅与字体也影响最终报告：原发布版使用浏览器底图及标注、启用LLM/VLM和审阅（并发上限15）。从公开示例创建配置时模型默认关闭，必须自行填入API/model_id/凭据并启用后才是模型生成流程；设置 use_satellite=false 可验证矢量图流程，但图件不会与发布版相同。模型叙述与 Word/PDF 分页也不保证逐字、逐像素一致。

**不要用5010报告服务的 `replan:true` 来复现固定控制点。** 当前该入口只接受 start/end/replan，重新规划时会清空 schemes 并打开自动搜索，因此本案例用上面的CLI。CLI成功后，如需通过5010复用这次路线，可用案例配置启动报告服务，并提交相同起终点、`replan:false`；这会复用已生成的路线归档，重新生成报告。

### 锁定原后端的展开参数

上述最小 request 与当时发出的请求字段一致，但未填写的求解选项由后端默认值决定。若后端版本/默认配置变动，即使控制点相同也可能得到不同路线。下面保留当时响应中的**完整公共 replay_request 字段**（剔除两方案不同的控制点和由配置填写的起终点）。如需减少默认值差异，将此对象作为案例配置的 `request`，同时保持上方 start/end/schemes 不变；不要把这些字段放到启动命令环境变量中。

<details>
<summary>展开：历史公共规划参数（不含API地址和密钥）</summary>

```json
{
  "cell_size": 100,
  "coarse_cell_size": 100,
  "coarse_review_action": null,
  "coarse_review_segments": null,
  "coarse_review_waypoints": null,
  "feature_adjustments": {
    "added_features": [],
    "deleted_ids": [],
    "modified_features": []
  },
  "fine_cell_size": 100,
  "max_forbidden_run": 1000.0,
  "min_tower_spacing": 100.0,
  "must_pass_polylines": [],
  "planning_bounds": [
    [
      830.1886685874921,
      902.272029891923
    ],
    [
      41442.992750710044,
      -44.60530805923554
    ],
    [
      41442.992750710044,
      17349.119704304452
    ],
    [
      994.8629882311719,
      18213.65988243377
    ]
  ],
  "relax_mode": "manual",
  "relax_regions": [],
  "scheme_count": 1,
  "solver_options": {
    "allow_base_solver_fallback": false,
    "allow_range_adaptive_widening": false,
    "coarse_corridor_candidate_count": 1.0,
    "coarse_diversity_penalty": 250.0,
    "coarse_diversity_radius_m": 500.0,
    "coarse_engineering_proxy_weight": 1.0,
    "coarse_review_action": null,
    "cost_model_version": "v1",
    "deturn_ranked_evaluation_limit": 8,
    "enable_any_angle": false,
    "enable_bidirectional": true,
    "enable_deturn": true,
    "enable_diversity_penalty": false,
    "enable_local_fine_grid": true,
    "enable_precise_cross_profile": false,
    "enable_precise_optimality_proof": false,
    "enable_precise_solver": true,
    "enable_race_layered_scheduling": false,
    "enable_relax_corridor": true,
    "enable_relax_exit_lock": false,
    "enable_repair_stage1": true,
    "enable_repair_stage2": true,
    "enable_repair_stage3": true,
    "enable_semantic_coarse": true,
    "heuristic_continuous_cross_dedup": true,
    "heuristic_forbidden_bucket_m": 0.0,
    "heuristic_improvement_patience_s": 5.0,
    "heuristic_label_limit": 0,
    "heuristic_local_parallel": true,
    "heuristic_merge_transition_feature_ids": true,
    "heuristic_span_bucket_m": 0.0,
    "heuristic_successor_bucket_degrees": 30.0,
    "heuristic_successors_per_bucket": 2.0,
    "heuristic_weight": 1.5,
    "local_fine_constraint_candidates": 4,
    "local_fine_max_expansions": 2,
    "parallel_bidirectional_precise": true,
    "pause_after_coarse_review": false,
    "precise_corridor_half_width_m": 400.0,
    "precise_cross_cost_mode": "multicell",
    "precise_cross_state_limit": 2000000,
    "precise_deterministic_tower_transition": true,
    "precise_direction_bucket_degrees": 10.0,
    "precise_engine": "python",
    "precise_feasible_search_mode": "heuristic",
    "precise_feasible_slice_states": 100000,
    "precise_feasible_slice_time_s": 20.0,
    "precise_feasible_state_limit": 2000000,
    "precise_feasible_time_budget_s": 600.0,
    "precise_heuristic_mode": "admissible",
    "precise_max_edge_length_m": 1200.0,
    "precise_optimize_time_budget_s": 0.0,
    "precise_proof_nested_widths_only": false,
    "precise_rust_span": false,
    "precise_vertex_stride_m": 100.0,
    "precise_vertex_stride_source": "request_or_default",
    "relax_coarse_k": 1.0,
    "relax_cost_per_m": 1.0,
    "relax_mode": "manual",
    "search_angle_tower_cost_weight": 1.0,
    "search_cross_length_cost_weight": 1.0,
    "search_cross_one_time_cost_weight": 1.0,
    "search_parallel_bonus_weight": 1.0,
    "search_straight_tower_cost_weight": 1.0,
    "search_tower_one_time_cost_weight": 1.0,
    "search_tower_point_cost_weight": null,
    "search_tower_run_cost_weight": null,
    "search_wire_cost_weight": 1.0,
    "segmented_fallback_length_m": 2400.0,
    "semantic_coarse": {
      "anchor_radius_m": 300.0,
      "area_drop_m2": 10000.0,
      "cluster_gap_m": 0.0,
      "diameter_m": 500.0,
      "elongation_ratio": 5.0,
      "event_bits": 16,
      "fee_thresholds": [
        100.0,
        500.0,
        1500.0
      ],
      "ratio_thresholds": [
        0.005,
        0.02,
        0.05
      ],
      "state_limit": 200000,
      "width_m": 200.0
    },
    "solve_range_margin_m": 500.0,
    "tower_cost_model_version": "statistical_towers_v1",
    "use_rtree_index": false,
    "use_sdf_heuristic": false,
    "use_sector_prefilter": false
  },
  "turn_weight": 1.0
}
```

</details>

其中包含原 planning_bounds、空 feature_adjustments、空 relax_regions 及求解参数。后端版本还必须兼容这些字段；环境变量开关、算法代码、并发与时间预算同样可能影响搜索结果，不能凭这份参数保证重新搜索得到完全相同的几何。

### 方式二：精确使用控制点案例的历史路线

若目标是复核**同一条历史路线**上的地物和报告，应另向维护方领取原运行的归档输入，而不是重新求解。需要把以下文件放到案例配置指定的 `outputs/case_reproduce/report/`（此输入包没有上传 Git）：

```text
map.json
map.raw.json.gz
upper/request.json
upper/response.json
lower/request.json
lower/response.json
```

使用方式一生成的案例配置，保持两个 schemes、`route_generation.enabled=false`，这次**不加 --plan**：

```bash
python -m road_description --config configs/config.case-reproduce.json
```

不要把历史 route_facts 或其他已生成结论一起混入新输出目录，先从响应与本地地物重新提取。要完全离线还需关闭在线底图和模型；这样保留历史路线几何，但文案/图件将采用回退方式。原始地图/响应与地物仍须同一版本。

可核对的原始数据 SHA256：

| 文件 | SHA256 |
| --- | --- |
| preprocessed/manifest.json | `0d0b25a77379fd21891b8eef582f2688de7e9574c84cdb49db54f45664a220ec` |
| preprocessed/m1/standardized_features.gpkg | `56853dde2e45d858ddd74ff3a5d32b82f561e9602791a59fd94d648ef0a935a1` |
| preprocessed/m3/rule_config.json | `6f0f050a9194dfbafb9b634517291d713bfa1a903722fd0635b5690a277e614b` |

报告生成后对照 `route_facts.json` 的 scheme.geometry_hash（由项目算法计算，不是直接对文件取哈希）：北方案为 `4a4a4644906a6d966903576329f45f1410f24c6ace391ea8f8a1098199e8c25d`，南方案为 `4c56dcb9b437de9c6256fb64cbeb63b1987eedbb648d7914f8dbca6819ecaabd`。补充道路/生态GDB、DEM和原稿也应领取同版；只有这三个预处理哈希一致不足以说明所有报告材料一致。

## 接口、资料与校验

### 公网工作台连接独立计算机上的规划器

RRA 接收工程和起终点，计算机上的 `opt_v56` 验证坐标、按走廊控制点求解，RRA 收取真实候选路线与地图快照，再执行 GIS 分析、模型调用和 Word/PDF 合册。规划器与报告侧的工程数据需覆盖同一区域，坐标使用规划地图的本地 X、Y（米）。公网机器仍需保留报告侧的 `roaddata`、归档与成稿空间，并承担 GIS 和排版开销。

1. 在装有 `opt_v56` 和工程预处理数据的计算机上启动服务。本机可在已激活 `route_opt` 的终端执行：

   ```bash
   cd /home/ubnutu/sysu/opt_vv/opt_v56
   ROUTE_LOCAL_CPU_AFFINITY=inherit taskset -c 2,4,12,14 bash tools/run_local.sh
   ```

2. 两台机器已有互通的内网时，把报告服务的 `RRA_PLANNER_URL` 设为可达的规划器地址。若计算机只有出站 SSH，在计算机的另一个终端建立转发。以下 `rra-tunnel` 代表服务器上已有且允许端口转发的 SSH 账号，请替换为实际账号。保持该连接运行。

   ```bash
   ssh -NT -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=3 \
     -R 127.0.0.1:15000:127.0.0.1:5000 rra-tunnel@47.242.234.84
   ```

3. 在公网服务器上运行 `curl -fsS http://127.0.0.1:15000/api/health` 检查转发。给 RRA **服务进程**设置 `RRA_PLANNER_URL=http://127.0.0.1:15000`，优先于报告 JSON 的 `planner_url`。若规划器启用了鉴权，另在 RRA 服务的私有环境文件设置 `ROAD_PLANNER_TOKEN` 为规划器的访问令牌。使用 systemd 时，可用 `systemctl edit rra-workbench.service` 加入以下覆盖项，再运行 `systemctl daemon-reload` 与 `systemctl restart rra-workbench.service`。重启前等正在生成的报告完成。

   ```ini
   [Service]
   Environment="RRA_PLANNER_URL=http://127.0.0.1:15000"
   ```

4. 登录工作台，进入「项目总览 → 本工程的线路案例 → 按起终点规划」。页面通过 `GET /api/planner/status` 检查计算机连接及预处理地图读取权限。填写起终点并提交后，可点「在工程中查看本次案例」查看报告、进度和日志。每次新提交生成独立案例，重试则在同一案例下保留前一次记录。

坐标表单提交后的地址含任务编号，刷新页面可恢复任务状态、日志及下载链接。求解中断时，「重新规划并生成报告」使用同一起终点和走廊参数。求解已经完成、报告失败或待复核时，「使用原线路重新生成」会校验两条路线响应的 SHA-256，复用该案例的地图快照和线路，并按当前模型配置重新生成报告。资料缺失或校验失败会提示核对归档。

只有实时坐标求解需要接通计算机。断线时可以直接在工程总览导入 2 至 6 条已有 KML/JSON，使用报告侧同版地图快照。已有线位无须再次求解。启用在线卫星底图时还需对应影像服务可达，仅使用本地 GIS 底图时设置报告配置 `use_satellite: false`。

```bash
RRA_REPORT_CONFIG=configs/config.local.json bash run_all.sh 5010
```

启动后访问 `http://127.0.0.1:5010/coordinates`，登录后填写坐标。已登录的浏览器可打开 `/api/health` 检查报告服务。首次网页/API提交必须请求重新规划（`replan: true`），或配置已有有效归档响应。仅5010健康正常不能证明5000或模型服务可用。

报告服务提供 `GET /api/health`、`POST /api/reports`（`start`、`end`、`replan`）、`GET /api/reports/<id>`，以及任务 `/log`、`/files/<path>` 下载和 `POST /api/reports/<id>/cancel`。服务调用外部规划接口；完整报告还需要本地 GIS 数据，只有起终点不足以凭空生成地物事实。

补充资料格式见 [supplemental.example.json](report_agents/supplemental.example.json) 和 [materials.example.json](report_agents/materials.example.json)。调查、协议、专业结论须绑定当前路线和实际来源文件；程序检查来源及版本，不能替代人工签认。

运行目录保留 `route_facts.json`、跨越事件 CSV、方案响应、文档、运行日志、模型用量与审阅结果。技术执行成功不等同于工程合规获批；缺失资料须继续补充。模型调用可能产生费用，完整文档逐页审阅也会消耗较多 token。

```bash
python -m pytest -q
python tools/measure_report_run.py --config configs/config.local.resolved.json
```

第二条命令读取既有运行日志并写出用量统计 JSON/TXT，不会重新调用模型；需先完成一次报告生成及审阅。`tools/` 还保留数据审计和历史场景验收脚本；部分使用本机历史配置/输出，不能视为下载后即可运行的离线单测。

## 启动失败时先检查什么

| 现象 | 检查方向 |
| --- | --- |
| Connection refused / 请求5000失败 | opt_v56是否启动、是否在正确环境、端口是否一致；不是去启动5010替代 |
| Missing manifest | PREPROCESS_MANIFEST应为实际存在的预处理目录；不要带manifest.json文件名 |
| 提示需要真实预处理地图 | 后端是否误用了 --sample，是否载入正确工程 |
| 地图版本/坐标/事实哈希不匹配 | 两端须同版本数据；换数据后用新输出目录重跑，不能关闭校验硬拼旧事实 |
| 单独运行Agent提示缺map.json/response.json | 新机器没有归档，先运行完整入口 --plan；outputs/latest不能当运行输入 |
| 缺dem/GDB/参考PDF | 按roaddata说明领取并放置，配置中的图层名也须匹配 |
| 模型缺凭据/回退到模板 | 检查本地配置的enabled、api_base、model_id、credential_file与环境变量；代码运行成功不等于模型调用成功 |
| Word有了但PDF缺失 | 安装LibreOffice并检查soffice；补齐字体后复核分页 |
| 卫星图不可用 | 检查规划端底图授权、网络、Chromium和系统依赖；矢量图可跑流程但不能宣称卫星截图已验收 |
| taskset报无效参数 | 改成本机允许的CPU或取消外层绑定，检查后端本地亲和性设置 |

全部运行依赖与尚缺业务资料另见[交接清单](docs/REQUIRED_INPUTS.md)。本机 `du -sh roaddata` 显示约 3.3 GiB，包含行政区和候选线；另需预留模型运行记录、任务图件、文档、依赖和临时渲染文件所需空间。

## 发布范围

参见 [待推送审阅清单](docs/PUBLISH_REVIEW.md) 和 [逐文件清单](docs/PUBLISH_FILES.txt)。这两份清单记录报告模块的发布范围。跨模块改动在同一个 RRA 仓库中按文件提交。规划系统和原始 GIS 单独交接。

本地旧说明、过程记录、表格及不再被脚本引用的配置已移入忽略的 `local_archive/`，迁移哈希记录见该目录的 `整理记录.json`。运行配置和历史工具引用的配置已统一移入 `configs/` 并忽略，代码与命令已同步；旧输出保留原路径，避免破坏证据引用。不得把本地归档整体加入 Git。

## 更改工作台端口

从 RoadDescription 运行 `bash run_all.sh 5010` 后，打开 `http://127.0.0.1:5010/workbench/#description`。报告和征询函使用同源登录。坐标规划表单位于 `/coordinates`。

### 报告里的线路与地物关系

路径描述（3.3.1）、方案比选和合规分析共用 `road_description/terminology.py` 的术语规则。GIS 先判断地物类别和空间关系，配置的生成模型按同一口径组织或审校文字。

| 报告用词 | 证据和写法 |
| --- | --- |
| 跨越 | 线路越过道路、铁路、河流或电力线。河流即使以面图层表示，也写“跨越河流”。隧道与地面线位重叠的记录留在内部事件表。 |
| 穿越 | 线路中心线进入保护区、生态红线等图示范围。进出里程另存于事件表。 |
| 临近 | 线路在对象附近，从范围外侧通过时可列最近平面距离。仅触及边界时注明“仅接触边界”。 |
| 占用 | 由实际塔基、施工用地等已确认资料判定。只有线路投影或辅助筛查带时，占用情况列为待核。 |

报告禁用“交叉”。Word 导出时检查正文、图题、表格和页眉页脚，工作台编辑与模型改写也执行该限制。原始 GIS 数据和来源资料保留原文。

### 启动提示与生成耗时

服务启动时在终端打印 `[配置提示]`，每个任务也在自己的 `output/workflow.log` 打印所用配置。提示会列出未启用的模型、缺失的 API 地址、模型 ID、凭据变量名以及缺失的 KML 地图快照。密钥留空或用星号遮挡时，服务可启动，正文可使用模板。启用卫星图时，在 **opt_v56 进程环境**中配置 `TIANDITU_TK`；有缓存时可直接使用瓦片，在线取图失败则打印提示并使用矢量底图。

公开 KML 模板将 `llm.max_concurrency` 和 `vlm.max_concurrency` 都设为 10。完整任务会审阅描述、比选、推荐方案合规分册和合册的每一页，渲染后还需要等模型返回。日常只想先看成稿时，可在本地配置设 `quality_review.vision: false`，保留正文模型和文本审校，跳过逐页图片审阅。正式逐页验收再开启。

`quality_review.max_tokens` 是单次审校请求的输出上限。大埔 KML 模板为整册文本和页面审校预留 8192 Token；正文起草仍沿用各模型自己的上限。推理模型返回截断标记时，日志会报告对应上限，任务保留待复核状态。

### 初设说明书的路径描述与比选写法

每条候选线都计算地物、生成走向文字和合规分析。3.3 总图和 3.3.2 比较表保留全部候选方案，3.3.1 只展开推荐路径，3.4.8 至 3.5 也只刊登该方案。工作台保留全组导入记录。历史任务缺少推荐字段时仍能打开原有各分册。

1. `report_agents/common/selection.py` 先读取有来源且绑定本次几何版本的专业意见。没有已确认推荐时，排除收到反对意见的方案，依次比较选线限制类型数、生态红线穿越并集长度、主要跨越对象数和线路长度。同指标按导入顺序列示。所有方案均收到反对意见时停止自动推荐。程序给出工程比选偏好，审批状态单独保存。
2. `road_description/avoidance.py` 计算转角及地物关系，`road_description/route_story.py` 按里程串联出线、转向、跨越、绕行和行政区变化。端点优先使用明确站名或覆盖端点的具名地物，再结合县、镇、村定位。
3. 走向段落与区段图一一对应，结尾汇总线路长度、直线距离、曲折系数、海拔、风冰及行政区。逐次跨越、隧道、并行里程和内部检查记录保存在 `output/route_facts.json`、`output/agents/route_compliance/result.json` 和各方案 CSV。`output/narrative.json` 保留每个方案的文字。`output/recommendation.json` 记录入选 ID、排序依据和候选指标。推荐字段会同步到工作台案例及合册。
4. `road_description/terminology.py` 在生成、模型改写及人工保存时拦截内部复核提示、禁行判断、投影术语和括号次数。正文保留实际穿越的保护区，生态红线合计取并集，湿地等所属分项单独列明。

若有经确认且绑定当前线位的专项资料，可在 `agents.supplemental_file` 所指文件的 `schemes.<方案ID>.specialists` 中补充 `construction`（施工）、`maintenance`（运维）、`planning`（地方规划）、`retrofit`（迁改）、`environment`（环评）和 `investment`（概算）。每项沿用 `confirmed`、`source_file`、`text` 字段。缺少的专题资料列入内部清单。

出线和接入用语见 `templates/route_chapters.json`，图文对应见 `road_description/chapter_template.py`。本地甲方参考稿放在 `templates/references/`，不进 Git，运行时无需原稿。Word 样式仍由 `templates/route_description_v1.docx` 提供。


### 3.3.1 如何写作和校验

走向正文用“跨越”连接道路、河流、线路和面状地物。规划管控类别不作地名。底层相交记录保留在 `output/route_facts.json` 和地物事件表，比选、合规的专业指标和结论仍以量算为准。正文不能用“避让”替代实际发生的相交。

每幅图对应一个自然段。首段交代起点和出线方向，后续段落用地点衔接转向和跨越。上一幅已到达同一村时，下一段直接写线路在该村的转向。短距离内连续进出同一县界时，概括为两次跨越县界。篇末单列线路长度、海拔、风冰区及行政区等实际具备的资料。

- `road_description/route_story.py` 按实测里程编排每幅图的地名、转向、绕行和跨越。重复的同名或带编号跨越相隔至少 1.5 km 才写“再次跨越”，过滤隧道和邻近车道。无专名的河流、县道等不能据类别判断是同一对象。平行走线优先选有专名、连续至少 1.5 km 的最长一段。若另一段平行走线后 1 km 内又跨越该线路，且有不同村庄可定位，可再写一段。两条既有线共用一段走廊时，只用同时满足条件的重叠区间。以上距离均为报告选材参数。
- `road_description/route_writer.py` 把按里程排列的事实和逐段底稿送给 LLM。模型返回完整中文段落，自行安排主语、行进衔接与断句。程序按顺序匹配地物、关系、地点、方位和允许的同义写法，检查额外文字、重复句首和长句。未通过的段落带着错误原因和原事实单独重写，默认最多修订两轮，由 `llm.validation_retries` 控制。没有上传客户样稿，写作要求和示例已内置。
- `output/narrative.json` 可对照 `candidates[].outline`、离线文字 `candidates[].text`、采用的 `paragraphs[].text` 和每轮 `model_validation`。段落来源 `model` 为通过验证的模型正文，`gis` 为离线文字，`summary` 为直接取数的末段。部分段落回退时记录 `llm_partial` 和 `fallback_ids`，不能计为全模型通过。调用与费用统计见 `output/model_calls.json` 的 `route_draft` 和 `route_revision`。
- 生成一次后，比选、合册、网页共用同一份推荐方案正文。质量检查核对分册与合册内容，并把两次跨越的位置、平行段及绕行地物一同交给校对模型。独立运行比选时若没有共用稿，会按同一套规则重新撰写。

末段直接使用经量算的里程、曲折系数、海拔、风冰区及县区。高程资料完整且高差至少 100 m 时列出最高采样点所在村。缺少正式版次时只按原始图层名称说明风冰资料。甲方确认的内容可填入 `output/agents/补充资料待填写.json`，另存到任务输出目录外，通过 `agents.supplemental_file` 指向该副本。保留原 `route_geometry_hash`。每一项放在 `schemes.<方案ID>.specialists`，填 `confirmed: true`、可读取的 `source_file` 和 `text`。仅在来源文件存在、用户确认且几何版本一致时采用。确认状态由资料提供者负责，系统不自动核实附件原文。

| 字段 | 填写内容 |
| --- | --- |
| `start_terminal`、`end_terminal` | 进出线站址、构架或间隔的准确名称，优先于地图名称 |
| `weather_reference` | 风冰区图的正式图名及版次，数值仍从图层量取 |
| `vegetation`、`pollution` | 已确认可直接引用的一句植被描述或带图名和污区等级的专项结论 |
| `terrain` | 地形说明和 `records` 分段，每段含 `start_m`、`end_m`、`class`，全线覆盖才概括地形 |

### 沿线地物与走向细节

在 `road_description/route_detail.py` 维护所有项目共用的选材规则。每条导入线位独立量测，不依赖文件名、方位命名、方案数或预设文字长度。工作台导入、离线运行、分册和合册都使用同一份按里程排序的事实。

- 沿整条线查找具名地物，直线段也参与。顶层配置 `landmark_radius_m` 默认为 1000 米，设为 0 可关闭沿线地标补充，和转角半径 `turn_radius_m` 相互独立。线路已相交、接触或已用于转角说明的同名地物不重复写成附近地标。候选相距不足 600 米时优先保留保护区、水库、公园等具名对象，其次考虑桥梁、交通枢纽、主要道路等。
- 以实际线路与地物的最近点确定所在村和线路相对地物的方位。最近点只支持“从某地物某侧经过”，不能单凭距离写“为避让”。任务的 `output/沿线地标依据.csv` 记录入选地物、方位、距离、里程和来源编号。坐标详见 `output/route_facts.json` 的 `schemes[].nearby_landmarks`。
- 县界两侧各取 5 米核对乡镇的上级县区。无法对应时只写县区。进站前按实际所在村组织电力线跨越。山谷只选中心线确实经过、有村名定位且连续至少 100 米的代表性区段，每条路线最多两处，避免与主要跨越重复。
- 末段可补全线高低点、分县风冰资料和县区线路长度。仅在同一县区每次经过都完整对应同一组风冰参数时按县表述。县界不完整或分项之和与总长不符时省略分县长度。审校按 `narrative.json` 中该段的原始事实编号取证，不二次筛选。

### 如何核对转角和绕行

1. 依次读取线位顶点，跳过相邻重复坐标，只分析转角大于 15° 的位置。默认查找转角周围 1000 m 内的敏感面状地物。顶层配置 `turn_radius_m` 可以调整搜索半径。转角两边沿实际线位各取等长一段，单侧长度取搜索半径、前后相邻转角或端点距离中的最小值。
2. 排除实际线路全程进入或触及的地物及同名地物。无专名的地块若在本段有同类地块被线路触及，也不表述为避开。局部线路到目标边界的最近距离超过 500 m 时跳过。无专名且仅有延长线证据的地块，距离超过 350 m 时不写经过方位。
3. 将两端取样点直连，再把两边的取样长度各缩短 10% 重新直连。两条直连线都穿入同一地物内部超过 5 m，且实线未触及该地物，才写避让。若单侧长度大于 500 m 且未找到绕行依据，再以 500 m 和 450 m 各做一次直连，识别弯道内侧的小地块。两次必须在同一组取样中同时成立，同类地块的排除范围仍按初次取样计算。擦边、沿边和仅按原方向延伸会碰到地物，都不足以判断绕行。只有邻近证据时最多说明从哪侧经过。转前、转后方位分别按实际线路与边界的最近点计算。
4. 每个转角最多选一个地物，优先选绕行依据充分的对象。同一地物沿线只写一次。上述距离与取样比例为程序筛选参数。“为避让”是根据转角和两次直连推断的空间关系，不代表设计单位已确认选线意图。同一无名地物类别在 500 m 内同时有避让和较弱的侧向经过证据时，正文保留避让，另一条记录保留在分析数据中。

每次生成均在任务目录下保留 `output/转角与绕行依据.csv` 和 `output/route_facts.json`。前者列出各转角尝试和采用的单侧长度、采用的文字和排除原因，后者的 `schemes[].turns` 可查地物编号、方位及两次直连结果。需要看图时，在 RoadDescription 下用原任务配置和原始 GIS 数据重算。将命令中的任务 ID 替换为实际值。

```bash
.venv/bin/python tools/audit_turns.py --config "outputs/workbench_jobs/任务ID/config.json"
```

有入选地物时，工具会生成 `output/转角判读图.pdf`，推荐方案排在前面。图中的深蓝实线为实际路径，绿色为目标地物，橙色虚线和紫色点线为两次假设直连。判读图和 CSV 仅供内部查看，不并入交付报告。

### 在路径描述页提问和审校

打开已生成任务的「路径描述」，进入 3.3.1。「问本节内容或图件」默认读取本节已保存的正文、表格和图注；选择具体图件后，会把该图连同本节资料发给视觉模型。答复显示模型名称，可展开引用依据。问答按次处理，当前选择的章节和图片决定本次上下文。

需要改报告时，点「编辑此段」或「智能审校」，输入修改意见，核对建议后点「采用到编辑框」和「保存审校稿」。保存后可以直接下载本分册的审校 Word、PDF。若合册已生成，在描述、比选或合规页点击「生成审校合册」，将本任务四份分册已保存的正文修改汇入新的合册。系统按章节、南北方案和原段落核对，重新排版并核对目录页码。描述与比选对同一段的修改不一致、原稿版本变化或存在无法匹配的修订时会提示核对，不会静默丢弃改动。可在任务总览预览或下载审校合册，原稿仍可单独下载。再次修改任一分册后需重新生成。

从任务总览可直接阅读各分册，工作台地址会保留任务 ID。阅读推荐路径时，可在分册与合册原稿的对应章节之间跳转。浏览器同一标签页会保留章节位置、最近一次本节问答以及编辑框中尚未保存的草稿。问答依据中若引用正文段落，点击「审校引用段落」可直接打开该段；引用图片时可打开原图。

工作台任务下的 `revisions/assistant_calls.jsonl` 按次记录交互类型、模型配置名、耗时、状态和提供方返回的 token 用量。模型问题、段落正文和图片不会写入这份日志。报告生成阶段和逐页审阅的调用另见任务的 `output/model_calls.json`。
