# Workbench 总台前端

四个板块都从同一个登录页进入。在本机 `/home/ubnutu/sysu/opt_vv` 执行 `bash RRA/RoadDescription/run_all.sh 11079`，打开 `http://127.0.0.1:11079/workbench/#overview`。

| 板块 | 页面目录 | 从哪里改 |
| --- | --- | --- |
| 路径描述 `#description` | `modules/description/` | `index.html` 排列正文、合册、摘要与地图；`page.mjs` 定义章节与摘要列；`questions.mjs` 负责章节问答、图片选择与引用。 |
| 路径方案比选 `#comparison` | `modules/comparison/` | `index.html` 安排比较报告、指标摘要和叠加图；`page.mjs` 定义北、南方案的对照列。 |
| 路径合规分析 `#compliance` | `modules/compliance/` | `index.html` 安排审查报告和核查摘要；`page.mjs` 定义按案例方案切换分册、默认章节及摘要列。 |
| 协议征询函 `#letters` | `modules/letters/` | `index.html` 安排协议清单、函件预览和复核记录；`page.mjs` 负责起草、预览与导出；`letter-table-ui.mjs` 负责表格编辑；`assets/` 存用户下载的 Excel 模板。 |

每个目录的 `style.css` 维护本页样式。三个报告目录中的 `sample.mjs` 只服务于演示视图。四份 `index.html` 均由已登录的工作台加载；在浏览器中预览请使用表中的路由。

## 从旧目录找到新位置

| 原维护位置 | 当前入口 |
| --- | --- |
| `RoadDescription/road_description/workbench/routes.mjs`、`reader.mjs`、`style.css` | 三页共用部分移到 `Workbench/shared/reports/`，每页专属的布局和样式在上表的板块目录中。 |
| `ConsultationLetters/dist/letters-ui.mjs` | 函件页面实现在 `Workbench/modules/letters/page.mjs`。表格编辑、清单管理和 Excel 模板也在该目录，原 JS 路径保留兼容导入。 |
| `ConsultationLetters/dist/project-catalog.mjs`、`database-sync.mjs` | 工程目录与同步逻辑在 `Workbench/shared/projects/`，供四个板块共用。 |

`Workbench/dist/` 中的总台页面和 JavaScript 由服务直接提供。编辑总台或业务页面后，刷新浏览器即可验证。

顶部「工程管理」在四个板块共用。选择某工程版本后，可在征询函页处理该工程的协议，也可在三个报告页切换其线路案例。取消选择会清空当前视图，重新选中后仍可访问已有案例。报告页「归入已有案例」将案例及其各次生成一起关联到所选工程版本。总览按案例编号列出最新报告和历史生成记录，报告页、分享链接和征询函取证均定位到具体任务编号。两个同名案例可用编号区分。

同一账号可以在两个标签页分别选择不同的工程。打开工程管理会重新读取工程目录，刷新页面会恢复当前标签页的工程。登录或退出会同步到同一浏览器的其他工作台标签页。段落草稿、章节问答缓存和阅读位置按账号、工程版本和报告分别保存。已保存的报告修订仍供同工程成员协作查看。两个成员同时编辑同一工程时，后台核对修订号。刷新时发现未同步的修改与数据库版本冲突，可在工程管理选择「下载未合并的工程修改」取出本标签页的副本。

## 怎样独立改一个页面

以调换比选页地图和指标摘要的位置为例，在 `modules/comparison/index.html` 移动 `{{map}}` 和 `{{preview}}`，保存后刷新 `/workbench/#comparison` 即可。标题和布局改 HTML，样式改同目录 CSS。调整表头时同步核对后端每行指标的字段顺序。

三个报告页通过 `page.mjs` 导出的 `page` 对象接入。总台按 `modules/registry.mjs` 的路由标识选择页面，共用任务控制器取得选定任务的报告数据，再调用 `page.render(slots, job)`。HTML 中的 `{{reader}}`、`{{delivery}}`、`{{cards}}` 等插槽插入阅读器、合册和下载组件。新增页面交互可以在本页提供 `mount(main, job)`，在新渲染的元素上绑定事件。模型结果、用户输入等文本在放入模板插槽前需做 HTML 转义。函件页通过 `renderLetters` 和 `handleLetters` 接收工程、路径和工作台操作，沿用函件自己的任务流程。

## 共用部分与业务数据

| 位置 | 职责 |
| --- | --- |
| `dist/index.html`、`dist/entry.mjs`、`dist/app.mjs` | 工作台外壳、侧栏导航、工程管理弹窗和业务页面装配 |
| `dist/session-ui.mjs`、`dist/account.css` | 登录、账号管理、Token 明细和账号菜单 |
| `dist/report-model-settings.mjs`、`dist/model-settings.mjs` | 分别配置报告 LLM/VLM、征询函模型；密钥由后端保存，不写浏览器存储 |
| `backend/` | 账号校验、角色权限、会话和按账号记账 |
| `shared/projects/` | 工程目录、当前工程与版本、工程导入及数据库同步 |
| `shared/reports/` | KML / 线路 JSON 多方案导入、工程内案例切换、任务轮询、合册、文档阅读、公共段落审校和报告样式 |
| `shared/template.mjs` | 读取 HTML 与替换命名插槽 |
| `../RoadDescription/` | 路径报告业务 API、GIS、模型调用及 Word/PDF 生成 |
| `../ConsultationLetters/` | 征询函业务 API、起草规则、导入校验及文档导出。浏览器与 Node 共用的纯数据规则保存在 `dist/`。 |

本机配置、服务依赖与换机步骤见[仓库 README](../README.md)。在 RRA 根目录可运行 `(cd ConsultationLetters && npm test)` 和 `(cd RoadDescription && .venv/bin/python -m pytest -q)`；浏览器联测需要 Chrome、Playwright 及 Node.js 22+。


## 失败恢复与审校导出

报告页对生成失败、服务中断、已取消和待复核的任务提供“使用原线路重新生成”。确认后，后端沿用该案例的原始线路文件、地图快照和工程版本，以当前报告服务加载的模型及审校配置创建新任务。新任务记录来源任务编号，重复点击会返回已排队的重试任务。手工修改工程配置文件后需重启服务；网页保存模型配置后立即供后续任务使用。

段落审校保存后，可下载对应分册的审校 Word/PDF。在路径描述、比选或合规页点击“生成审校合册”，会汇入本案例各分册已保存的正文修订。后端按章节、方案、原文和段落次序对应，重排目录页码。描述和比选对同一段保存不同文字时会拒绝合并并提示冲突；任一分册再次修改后，需重新生成合册。原稿保留。表格、图件和 GIS 量算仍采用生成时的版本。

设置菜单中的“征询函模型配置”用于征询函，“路径报告模型配置”用于三个报告智能体及文字、图像问答。两个入口只对管理员开放。报告配置保存于 `RoadDescription/.secrets/report-models.json`，重启后恢复，空密钥保留原值；只有勾选清除才删除。测试已保存配置会真实调用相应模型，并登记账号 Token。报告任务提交时保存独立的凭据快照，换机时须随私有任务目录一起迁移，不能提交 Git。

## 协议清单管理与 GIS 接口

协议管理窗口在 `modules/letters/letter-table-ui.mjs`，支持表格编辑、新增事项、JSON 与 Excel 导入，以及对所选事项批量导出或删除。GIS 接口仍由 `RoadDescription/road_description/letter_candidates.py` 从 GIS 事实准备事项，经 `/api/kml-jobs/<id>/letter-candidates` 返回来源编号、区县代码、里程和空间关系；工程或版本不一致返回 409。

单位匹配沿用 `ConsultationLetters/backend/letter-resources.mjs` 的类型、区划或对象、有效期和关系规则。`POST /api/v1/letter-resources` 的 `recommend` 支持临时 `relations`，只预览候选，不写回单位目录和原有关系。人工确认后的来源证据随协议事项保存到当前工程，再接入已有函件起草、附件和复核流程。无目录匹配可留空待补，手填单位须填写管理归属依据。
