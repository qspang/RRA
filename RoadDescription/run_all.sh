#!/usr/bin/env bash
# Start the report workbench and both consultation-letter services on loopback.
set -euo pipefail
cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")"
report_dir=$PWD
letters_dir="$report_dir/../ConsultationLetters"
port=${1:-11079}
if [[ $# -gt 1 || ! $port =~ ^[1-9][0-9]{0,4}$ ]] || (( port > 65535 || port == 4328 || port == 5174 )); then
  echo '用法：bash RoadDescription/run_all.sh [工作台端口，默认 11079，避开 4328 和 5174]' >&2
  exit 2
fi
node_ready() { node -e 'process.exit(Number(process.versions.node.split(".")[0]) >= 22 ? 0 : 1)' 2>/dev/null; }
if ! node_ready; then
  candidates=("${NVM_DIR:-$HOME/.nvm}"/versions/node/v*/bin/node)
  latest=$(printf '%s\n' "${candidates[@]}" | sort -V | tail -n 1)
  if [[ -x $latest ]]; then export PATH="${latest%/node}:$PATH"; fi
fi
if ! node_ready; then echo '协议征询函需要 Node.js 22 或更高版本。' >&2; exit 1; fi
if [[ ! -d $letters_dir/node_modules ]]; then
  echo "请先在 $letters_dir 运行 npm ci。" >&2; exit 1
fi

pids=()
stop_services() {
  local pid
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
  for pid in "${pids[@]}"; do wait "$pid" 2>/dev/null || true; done
}
trap stop_services EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
(cd "$letters_dir" && PORT=4328 exec node server.mjs) &
pids+=("$!")
(cd "$letters_dir" && FRONTEND_PORT=5174 exec node frontend.mjs) &
pids+=("$!")
RRA_ENABLE_CONSULTATION=1 bash "$report_dir/run.sh" "$port" &
pids+=("$!")
wait -n "${pids[@]}"
