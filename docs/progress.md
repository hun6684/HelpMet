# 진행 상황 (Progress)

> 리빌드 진행 현황과 다음 할 일. 며칠 뒤 다시 열었을 때 여기부터 보면 됨.
> 최종 업데이트: 2026-07-15

## 한 줄 요약
건설안전 KOSHA GUIDE RAG 챗봇을 `HelpMet-rebuild`에 처음부터 재구현 중.
현재 **2단계(인덱싱)까지 완료**, 다음은 3단계(검색 코어).

## 단계별 현황

| 단계 | 내용 | 상태 | 산출물 |
|---|---|---|---|
| 0 | 프로젝트 뼈대·설정 | ✅ 완료 | `config.py`, `requirements.txt`, `.env.example` |
| 1 | PDF 청킹 (parent/child) | ✅ 완료 | `chunking.py`, `01_build_chunks.py` → parent 2,109 / child 11,922 |
| 2 | 임베딩 인덱싱 (bge-m3 → ChromaDB) | ✅ 완료 | `indexing.py`, `02_build_index.py` → ChromaDB 11,922개 + `parent_map.json` |
| 3 | 검색 코어 (BM25+Dense+RRF+리랭커+small-to-big) | ⬜ 다음 | `retriever.py` (예정) |
| 4 | 쿼리 재작성 (은어→표준어) | ⬜ | `query_rewrite.py` (예정) |
| 5 | 답변 생성 + CLI | ⬜ | `answer.py`, `03_ask.py` (예정) |
| 6 | 평가 준비 (baseline 비교) | ⬜ | `eval/` (예정) |

## 확정된 핵심 설계 (자세한 근거는 decisions.md)
- 태깅(category/task/space/keyword) **버림** — 죽은 코드였음
- parent/child small-to-big **유지**
- 검색 = BM25 + Dense 하이브리드 + RRF + **로컬 리랭커**(bge-reranker-v2-m3)
- 임베딩 = **bge-m3** 하나로 통일 (M4 MPS 가속)
- 기존 `3_4차/`는 baseline으로 보존 → 나중에 정량 비교

## 다시 이어갈 때 (환경 복구)
```bash
cd ~/Desktop/HelpMet-rebuild
# 가상환경은 .venv (conda 아님). 라이브러리 설치:
./.venv/bin/pip install -r requirements.txt

# 청크·인덱스는 gitignore라 clone 후엔 재생성 필요:
./.venv/bin/python scripts/01_build_chunks.py   # ~2분
./.venv/bin/python scripts/02_build_index.py    # ~11분 (bge-m3 다운로드 포함)
```

## 알려진 이슈 / 메모
- 자동 로그 훅(logs/)은 세션 시작 시점에 `.claude/`가 있어야 작동 → 세션 재시작 후부터 기록됨
- 승인 훅: `.approved` 있으면 파일 수정 허용. 작업 중엔 열어두고 마칠 때 `rm .approved`
- 원격: `github.com/hun6684/HelpMet` (브랜치 `feat/rag-pipeline`은 로컬에만, 아직 push 안 함)

## git 커밋 이력 (feat/rag-pipeline)
- `809130d` 인덱싱 파이프라인 (2단계) + 파일명 버그 수정
- `9318c3c` config + 청킹 파이프라인 (0~1단계)
- `91ac4e2` 프로젝트 가드레일·워크플로우 인프라
