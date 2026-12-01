#!/usr/bin/env bash
# Run the three report agents and their integrated web UI on one loopback port.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
port=${1:-11079}
if [[ $# -gt 1 || ! $port =~ ^[1-9][0-9]{0,4}$ ]] || (( port > 65535 )); then
  echo '用法：bash RoadDescription/run.sh [端口号 1-65535]' >&2
  exit 2
fi
if [[ -z ${RRA_INTERNAL_TOKEN:-} ]]; then
  exec bash run_all.sh "$port"
fi
config=${RRA_REPORT_CONFIG:-configs/config.dapu-kml.json}
if [[ -n ${RRA_REPORT_CONFIG:-} && ! -f $config ]]; then
  echo "找不到报告配置：$config" >&2; exit 1
fi
if [[ ! -f $config ]]; then
  echo '[配置提示] 尚无 configs/config.dapu-kml.json，暂用公开模板。请复制 config.dapu-kml.example.json 为 config.dapu-kml.json，配置数据和 API 后重启。' >&2
  config=configs/config.dapu-kml.example.json
fi
report_python=${RRA_REPORT_PYTHON:-.venv/bin/python}
if ! command -v "$report_python" >/dev/null; then
  echo "找不到报告运行环境 $report_python。请安装 requirements.txt，或通过 RRA_REPORT_PYTHON 指定解释器。" >&2
  exit 1
fi
exec "$report_python" -m road_description.service --config "$config" --jobs outputs/workbench_jobs --port "$port" --workbench
