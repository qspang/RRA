# Workbench 总台前端

四个板块都从同一个登录页进入。在本机 `/home/ubnutu/sysu/opt_vv` 执行 `bash RRA/RoadDescription/run_all.sh 11079`，打开 `http://127.0.0.1:11079/workbench/#overview`。

| 板块 | 页面目录 | 从哪里改 |
| --- | --- | --- |
| 路径描述 `#description` | `modules/description/` | `index.html` 排列正文、合册、摘要与地图；`page.mjs` 定义章节与摘要列；`questions.mjs` 负责章节问答、图片选择与引用。 |
| 路径方案比选 `#comparison` | `modules/comparison/` | `index.html` 安排比较报告、指标摘要和叠加图；`page.mjs` 定义北、南方案的对照列。 |
| 路径合规分析 `#compliance` | `modules/compliance/` | `index.html` 安排审查报告和核查摘要；`page.mjs` 定义南北分册切换、默认章节及摘要列。 |
| 协议征询函 `#letters` | `modules/letters/` | `index.html` 安排协议清单、函件预览和复核记录；`page.mjs` 负责起草、预览与导出；`letter-table-ui.mjs` 负责表格编辑；`assets/` 存用户下载的 Excel 模板。 |

每个目录的 `style.css` 维护本页样式。三个报告目录中的 `sample.mjs` 只服务于演示视图。四份 `index.html` 均由已登录的工作台加载；在浏览器中预览请使用表中的路由。

## 从旧目录找到新位置

| 原维护位置 | 当前入口 |
| --- | --- |
| `RoadDescription/road_description/workbench/routes.mjs`、`reader.mjs`、`style.css` | 三页共用部分移到 `Workbench/shared/reports/`，每页专属的布局和样式在上表的板块目录中。 |
| `ConsultationLetters/dist/letters-ui.mjs` | 函件页面实现在 `Workbench/modules/letters/page.mjs`。表格编辑、清单管理和 Excel 模板也在该目录，原 JS 路径保留兼容导入。 |
| `ConsultationLetters/dist/project-catalog.mjs`、`database-sync.mjs` | 工程目录与同步逻辑在 `Workbench/shared/projects/`，供四个板块共用。 |

`Workbench/dist/` 中的总台页面和 JavaScript 由服务直接提供。编辑总台或业务页面后，刷新浏览器即可验证。

## 怎样独立改一个页面

以调换比选页地图和指标摘要的位置为例，在 `modules/comparison/index.html` 移动 `{{map}}` 和 `{{preview}}`，保存后刷新 `/workbench/#comparison` 即可。标题和布局改 HTML，样式改同目录 CSS。调整表头时同步核对后端每行指标的字段顺序。

三个报告页通过 `page.mjs` 导出的 `page` 对象接入。总台按 `modules/registry.mjs` 的路由标识选择页面，共用任务控制器取得当前工程的报告数据，再调用 `page.render(slots, job)`。HTML 中的 `{{reader}}`、`{{delivery}}`、`{{cards}}` 等插槽插入阅读器、合册和下载组件。新增页面交互可以在本页提供 `mount(main, job)`，在新渲染的元素上绑定事件。模型结果、用户输入等文本在放入模板插槽前需做 HTML 转义。函件页通过 `renderLetters` 和 `handleLetters` 接收工程、路径和工作台操作，沿用函件自己的任务流程。

## 共用部分与业务数据

| 位置 | 职责 |
| --- | --- |
| `dist/index.html`、`dist/entry.mjs`、`dist/app.mjs` | 工作台外壳、侧栏导航、工程管理弹窗和业务页面装配 |
| `dist/session-ui.mjs`、`dist/account.css` | 登录、账号管理、Token 明细和账号菜单 |
| `backend/` | 账号校验、角色权限、会话和按账号记账 |
| `shared/projects/` | 工程目录、当前工程与版本、工程导入及数据库同步 |
| `shared/reports/` | KML 导入、任务轮询、合册、文档阅读、公共段落审校和报告样式 |
| `shared/template.mjs` | 读取 HTML 与替换命名插槽 |
| `../RoadDescription/` | 路径报告业务 API、GIS、模型调用及 Word/PDF 生成 |
| `../ConsultationLetters/` | 征询函业务 API、起草规则、导入校验及文档导出。浏览器与 Node 共用的纯数据规则保存在 `dist/`。 |

本机配置、服务依赖与换机步骤见[仓库 README](../README.md)。在 RRA 根目录可运行 `(cd ConsultationLetters && npm test)` 和 `(cd RoadDescription && .venv/bin/python -m pytest -q)`；浏览器联测需要 Chrome、Playwright 及 Node.js 22+。
