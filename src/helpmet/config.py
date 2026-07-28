"""프로젝트 전역 설정.

모든 경로·모델명·검색 파라미터를 여기 한 곳에서 관리한다.
(기존 코드는 파일마다 임베딩 모델이 달라 검색이 어긋나는 문제가 있었음 → 단일 소스로 고정.)

주의: API 키 같은 비밀값은 여기 두지 않는다. 그건 .env에 두고 os.getenv로 읽는다.
"""
from pathlib import Path

# ── 경로 (하드코딩 절대경로 금지 → 프로젝트 루트 기준 상대 계산) ──
BASE_DIR = Path(__file__).resolve().parents[2]   # .../HelpMet-rebuild
RAW_PDF_DIR = BASE_DIR / "data" / "raw_pdfs"      # 원본 PDF 77개
CHUNK_DIR = BASE_DIR / "data" / "chunks"          # 청킹 산출물
CHROMA_DIR = BASE_DIR / "data" / "chroma_db"      # 벡터 인덱스

# ── 모델명 (파일 간 불일치 방지를 위해 한 곳에서만 정의) ──
EMBEDDING_MODEL = "BAAI/bge-m3"                   # 임베딩 (표·긴 문서에 강함)
RERANKER_MODEL = "BAAI/bge-reranker-v2-m3"        # 로컬 리랭커
LLM_MODEL = "gpt-4.1-mini"                        # 쿼리 재작성·답변 생성

# ── 검색 파라미터 (튜닝 대상) ──
BM25_TOP_K = 50        # 키워드(BM25) 검색 후보 수
DENSE_TOP_K = 50       # 벡터(Dense) 검색 후보 수
RRF_K = 60             # Reciprocal Rank Fusion 상수
RRF_TOP_K = 40         # RRF 융합 후 리랭커에 넘길 후보 수
RERANK_TOP_N = 5       # 리랭커가 최종적으로 남길 child 수

# ── 청킹 파라미터 (기존 값 유지, 나중에 튜닝) ──
MIN_CHUNK_LENGTH = 20  # 이보다 짧은 청크는 버림
MAX_DEPTH = 3          # 목차 계층 최대 깊이 (depth_1/2/3)

# ── 임베딩 실행 파라미터 ──
# child 청크는 검색용이라 짧다. bge-m3 기본 8192 토큰을 그대로 쓰면
# MPS(M4)에서 attention 버퍼가 폭발(수십 GiB)하므로 512로 제한한다.
EMBED_MAX_SEQ_LENGTH = 512
EMBED_BATCH = 32       # 한 번에 임베딩할 청크 수 (메모리 여유에 맞게)

# ── ChromaDB 컬렉션 이름 (baseline과 겹치지 않게) ──
COLLECTION_NAME = "helpmet_child_chunks"


def summary() -> dict:
    """현재 설정 스냅샷. 평가 결과와 함께 저장해 '어떤 조건의 결과'인지 추적."""
    return {
        "embedding_model": EMBEDDING_MODEL,
        "reranker_model": RERANKER_MODEL,
        "llm_model": LLM_MODEL,
        "bm25_top_k": BM25_TOP_K,
        "dense_top_k": DENSE_TOP_K,
        "rrf_k": RRF_K,
        "rrf_top_k": RRF_TOP_K,
        "rerank_top_n": RERANK_TOP_N,
        "min_chunk_length": MIN_CHUNK_LENGTH,
        "max_depth": MAX_DEPTH,
        "collection_name": COLLECTION_NAME,
    }
