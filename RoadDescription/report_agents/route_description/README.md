# 路径描述 Agent

3.3.1 推荐路径正文。每条候选线都有独立的中间叙述，出稿时按统一推荐结果选择。选线口径见 `report_agents/common/selection.py`。实现位于本目录 `agent.py`，通过 `report_agents/registry.py` 注册，公共地物与资料处理位于 `report_agents/common/`。

在项目根目录运行：

```bash
python -m report_agents --config configs/config.local.resolved.json --agents route_description
```

配置名以首次规划产生的 resolved 文件为准。独立执行前必须备齐同一起终点的两个或更多方案响应及地图快照，并配置对应预处理地物目录。输出为插件结果 JSON 和 Word/PDF；事实和证据沿用公共上下文，不凭模型补造缺失资料。

可通过 `agents.enabled` 选择插件。仅当比选与合规插件都运行且 `agents.assembly.enabled` 开启时生成合成报告。路径描述独立运行不会连带运行另两个插件。

安装、数据准备、模型配置、完整流程及个人交付边界参见[项目 README](../../README.md)。

开发分工及共享模块修改边界见[开发说明](../../docs/DEVELOPMENT.md)。地物统一从项目配置指定的 `roaddata/` 读取，插件内不要硬编码机器路径或各自复制凭据；资料结构见[数据目录说明](../../roaddata/README.md)。

## 3.3.1 的维护入口

`road_description/route_story.py` 编排事件和图幅，`avoidance.py` 计算绕行，`route_writer.py` 调用模型撰写完整段落并逐段校验、修订。`report_agents/common/specialists.py` 汇集末段资料。模型不改里程和工程量。比选与合册复用同一稿件，避免在两个插件分别起草同一节。

走向章节由 `templates/route_chapters.json` 定义首尾写法，`road_description/terminology.py` 单独定义走向用词。3.3.1 中同一地点的连续地物按里程顺序写“跨越”。两次直连均进入、实线未进入也未触及的地物，才可用“避让”，且须保留经过方位。规划管控标签留在底层证据中。专业比选和合规表格沿用各自指标术语。

新增地点和线路细节时，先在 `road_description/route_detail.py` 按线位和地物关系挑选证据，再由 `route_story.py` 放入沿线顺序。直线段的具名地标和转角避让分开处理，分别查 `output/沿线地标依据.csv`、`output/转角与绕行依据.csv`。新增展示类型时将其原始编号传给 `cited_details`，以便校对模型能核实对应的地物记录。

排查某句话时，先从任务的 `output/narrative.json` 查看段落来源、事实编号、修订记录，再按编号查 `route_facts.json`。模型请求用途为 `route_draft` 和 `route_revision`。检查专题资料、模型回退和地物规则见[路径描述开发说明](../../README.md#331-如何写作和校验)。
