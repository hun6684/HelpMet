#!/usr/bin/env bash
# PostToolUse 훅: 실행한 도구 이름·입력·건드린 파일을 시간과 함께 logs/tools.jsonl에 기록한다.
# Write/Edit/NotebookEdit의 대용량 본문(content/new_string/old_string/new_source)은
# 전체 대신 길이(_len)로 축약한다.
set -euo pipefail

input="$(cat)"

project_dir="${CLAUDE_PROJECT_DIR:-}"
if [[ -z "$project_dir" ]]; then
  project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi

log_dir="$project_dir/logs"
mkdir -p "$log_dir"

ts="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

printf '%s' "$input" | jq -c --arg ts "$ts" '
  def shrink(k): if has(k) then (.[k + "_len"] = (.[k] | length) | del(.[k])) else . end;
  {
    ts: $ts,
    type: "tool",
    session_id: .session_id,
    tool: .tool_name,
    file: (.tool_input.file_path // .tool_input.notebook_path // null),
    input: (
      (.tool_input // {})
      | shrink("content")
      | shrink("new_string")
      | shrink("old_string")
      | shrink("new_source")
    )
  }' >> "$log_dir/tools.jsonl"

# 로깅은 실패해도 작업을 막지 않는다.
exit 0
