#!/usr/bin/env bash
# Start the report workbench and the shared account and letter API on loopback.
set -euo pipefail
cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")"
report_dir=$PWD
letters_dir="$report_dir/../ConsultationLetters"
port=${1:-11079}
export RRA_ACCOUNT_PORT=${RRA_ACCOUNT_PORT:-4328}
if [[ ! $RRA_ACCOUNT_PORT =~ ^[1-9][0-9]{0,4}$ ]] || (( RRA_ACCOUNT_PORT > 65535 )); then
  echo "RRA_ACCOUNT_PORT 需要有效的端口号" >&2; exit 2
fi
if [[ $# -gt 1 || ! $port =~ ^[1-9][0-9]{0,4}$ ]] || (( port > 65535 || port == RRA_ACCOUNT_PORT )); then
  echo '用法：bash RoadDescription/run_all.sh [工作台端口，默认 11079，避开账号服务端口]' >&2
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
RRA_INTERNAL_TOKEN=$(node -p "require('node:crypto').randomBytes(32).toString('hex')")
export RRA_INTERNAL_TOKEN
if ! node -e 'const n=require("node:net"); const s=n.createServer(); s.on("error",()=>process.exit(1)); s.listen(Number(process.env.RRA_ACCOUNT_PORT),"127.0.0.1",()=>s.close())'; then
 echo "账号服务端口 ${RRA_ACCOUNT_PORT} 已占用" >&2; exit 1
fi
(cd "$letters_dir" && PORT="$RRA_ACCOUNT_PORT" exec node server.mjs) &
pids+=("$!")
for ((attempt=0; attempt<80; attempt++)); do
  if curl -fsS --max-time 1 "http://127.0.0.1:$RRA_ACCOUNT_PORT/api/v1/auth/session" >/dev/null 2>&1; then break; fi
  if ! kill -0 "${pids[0]}" 2>/dev/null; then wait "${pids[0]}"; exit 1; fi
  sleep 0.25
done
curl -fsS --max-time 2 "http://127.0.0.1:$RRA_ACCOUNT_PORT/api/v1/auth/session" >/dev/null
bash "$report_dir/run.sh" "$port" &
pids+=("$!")
wait -n "${pids[@]}"
