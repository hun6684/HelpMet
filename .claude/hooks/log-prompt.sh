#!/usr/bin/env bash
# UserPromptSubmit 훅: 사용자가 제출한 프롬프트를 시간과 함께 logs/prompts.jsonl에 기록한다.
set -euo pipefail

input="$(cat)"

project_dir="${CLAUDE_PROJECT_DIR:-}"
if [[ -z "$project_dir" ]]; then
  project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi

log_dir="$project_dir/logs"
mkdir -p "$log_dir"

ts="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

printf '%s' "$input" | jq -c --arg ts "$ts" '{
  ts: $ts,
  type: "prompt",
  session_id: .session_id,
  prompt: .prompt
}' >> "$log_dir/prompts.jsonl"

# 로깅은 실패해도 작업을 막지 않는다.
exit 0
