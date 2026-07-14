#!/usr/bin/env bash
# PreToolUse 훅: 프로젝트에 .approved 표시가 없으면 파일 수정을 차단한다.
# 대상 툴: Write / Edit / NotebookEdit (settings.json의 matcher로 지정)
#
# 종료 코드:
#   0 = 통과 (수정 허용)
#   2 = 차단 (blocking error, stderr가 모델에게 전달됨)

set -euo pipefail

# 훅 입력(JSON)을 stdin으로 받는다.
input="$(cat)"

# 프로젝트 루트: Claude Code가 넘겨주는 env를 우선 사용, 없으면 훅 스크립트 위치로 유추.
project_dir="${CLAUDE_PROJECT_DIR:-}"
if [[ -z "$project_dir" ]]; then
  project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi

# 수정하려는 파일 경로를 뽑아낸다.
file_path="$(printf '%s' "$input" | jq -r '.tool_input.file_path // .tool_input.notebook_path // ""')"

# 예외 1: 승인 표시 파일 자체는 항상 허용 (데드락 방지).
# 예외 2: .claude/ 하위 설정/훅 파일은 항상 허용 (훅 스스로 잠기는 것 방지).
case "$file_path" in
  "$project_dir/.approved"|*/.approved)
    exit 0 ;;
  "$project_dir/.claude/"*|*/.claude/*)
    exit 0 ;;
esac

# 승인 표시가 있으면 통과.
if [[ -f "$project_dir/.approved" ]]; then
  exit 0
fi

# 승인 표시가 없으면 차단.
echo "차단됨: 이 프로젝트에 승인 표시(.approved)가 없어 파일 수정을 막았습니다." >&2
echo "사용자가 명시적으로 승인하면 '.approved' 파일을 생성하세요 (예: touch \"$project_dir/.approved\")." >&2
echo "대상 파일: ${file_path:-(알 수 없음)}" >&2
exit 2
