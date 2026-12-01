# 输电线路设计智能体

- [路径描述、方案比选与合规分析工作台](RoadDescription/README.md)
- [协议征询函智能体及知识库](ConsultationLetters/README.md)

## 三人协同开发

三位负责人各自克隆整个 RRA 仓库，在各自的分支开发。两个顶层目录共用仓库根目录的 `.git`。要向本仓库推送分支，每位同事需要有仓库写权限，并在自己的电脑上使用自己的 GitHub 账号认证。

| 分工 | 主要修改位置（相对仓库根目录） |
| --- | --- |
| 路径描述（3.3.1、3.3.2） | 从 `RoadDescription/report_agents/route_description/agent.py` 进入。走向、地物叙述和排版主要在 `RoadDescription/road_description/` 下的 `narrative.py`、`chapter_template.py`、`document.py`。 |
| 路径方案比选（3.3、3.3.3） | `RoadDescription/report_agents/route_comparison/`，负责比选指标、比较表和结论，复用路径描述的南北方案正文。 |
| 路径合规（3.4.8 至 3.4.11、3.5） | `RoadDescription/report_agents/route_compliance/`，负责专题核查、证据和配图。 |

`RoadDescription/report_agents/common/` 的 GIS 量算和文档组件由三个板块共用。改到这些文件时，在 PR 中注明涉及哪些分册、采用哪个案例验证。工作台导入、跳转、阅读和审校页面在 `RoadDescription/road_description/workbench/`。协议征询函有独立的前后端，位于 `ConsultationLetters/`。

### 从克隆到合并

下面以方案比选为例。路径描述、合规负责人可分别取分支名 `feature/route-description` 和 `feature/route-compliance`。

```bash
git clone https://github.com/qspang/RRA.git
cd RRA
git switch -c feature/route-comparison
```

完成修改后，从仓库根目录运行以下命令。先在 `changesummary.txt` 的「工程交接」记下本次改动和验证结果，再刷新其中的 Git 历史。如果还修改了测试或共享组件，一并按实际文件名暂存。

```bash
python3 RoadDescription/tools/update_changesummary.py
git add RoadDescription/report_agents/route_comparison/ RoadDescription/changesummary.txt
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
| 联调前端或规划器 | 工作台外壳需另行克隆。用起终点重新求解时，还需可访问的 `opt_v56` 规划服务。已有南北 KML 时，可用对应的本地地图快照生成报告。[工作台部署](RoadDescription/README.md) |

如果通过移动硬盘交接，完整复制包含隐藏目录 `.git` 的 `RRA/` 可以保留提交历史和远端配置。复制前在源机用 `git status -sb` 确认未提交改动，并单独处理 `.secrets/`、`.env` 和本机配置：文件复制工具也会拷走被 Git 忽略的内容。接收人在副本中用 `git remote -v`、`git status -sb` 核对仓库，再重建本机运行环境。
