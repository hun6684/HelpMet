"""3단계: 검색 코어 (LLM 없음).

파이프라인:
    질문
     → BM25(키워드) 검색  +  Dense(벡터) 검색     (하이브리드)
     → RRF로 두 순위 융합
     → 로컬 리랭커(bge-reranker-v2-m3)로 재정렬
     → 상위 child의 parent_id로 부모 문서 로드 (small-to-big)
     → 관련 parent 청크 리스트 반환

이 모듈은 LLM을 부르지 않는다. search(query) -> list[parent chunk] 만 제공하며,
답변 생성(answer.py)과 완전히 분리되어 있어 검색 품질만 따로 평가할 수 있다.

무거운 라이브러리는 지연 임포트한다.
"""
import json

from . import config


def rrf_fuse(rankings: list[list[str]], k: int = config.RRF_K) -> list[tuple[str, float]]:
    """Reciprocal Rank Fusion.

    rankings: 여러 개의 순위 리스트 (각각 chunk_id를 순위대로 나열).
    반환: (chunk_id, 융합점수) 내림차순 리스트.
    각 리스트에서 순위 r(0부터)일 때 1/(k+r+1)을 더한다.
    """
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, cid in enumerate(ranking):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank + 1)
    return sorted(scores.items(), key=lambda x: x[1], reverse=True)


class Retriever:
    """검색에 필요한 자원(임베딩 모델, 리랭커, BM25, ChromaDB, parent_map)을
    한 번 로드해 재사용한다."""

    def __init__(self):
        self._embed_model = None
        self._reranker = None
        self._collection = None
        self._bm25 = None
        self._kiwi = None
        self.children: list[dict] = []
        self.child_by_id: dict[str, dict] = {}
        self.parent_map: dict[str, dict] = {}
        self._load()

    # ── 로딩 ──────────────────────────────────────────────────────
    def _load(self):
        import chromadb
        from sentence_transformers import CrossEncoder, SentenceTransformer

        from .indexing import get_device, load_child_chunks

        device = get_device()
        print(f"[retriever] 로딩 시작 (device={device})")

        # 임베딩 모델 (질문을 벡터로) + 리랭커
        self._embed_model = SentenceTransformer(config.EMBEDDING_MODEL, device=device)
        self._embed_model.max_seq_length = config.EMBED_MAX_SEQ_LENGTH
        self._reranker = CrossEncoder(
            config.RERANKER_MODEL, device=device,
            max_length=config.EMBED_MAX_SEQ_LENGTH,  # MPS 메모리 폭발 방지
        )

        # ChromaDB 컬렉션
        client = chromadb.PersistentClient(path=str(config.CHROMA_DIR))
        self._collection = client.get_collection(config.COLLECTION_NAME)

        # child 청크 + parent_map
        self.children = load_child_chunks()
        self.child_by_id = {c["chunk_id"]: c for c in self.children}
        pm_path = config.CHUNK_DIR / "parent_map.json"
        self.parent_map = json.loads(pm_path.read_text(encoding="utf-8"))

        # BM25 인덱스 (kiwi 토큰화 후 구축)
        self._build_bm25()
        print(f"[retriever] 준비 완료 (child {len(self.children)} / parent {len(self.parent_map)})")

    def _build_bm25(self):
        from kiwipiepy import Kiwi
        from rank_bm25 import BM25Okapi

        self._kiwi = Kiwi()
        print("[retriever] BM25 코퍼스 토큰화 중...")
        corpus = [self._tokenize(c["content"]) for c in self.children]
        self._bm25 = BM25Okapi(corpus)
        # child 순서 = corpus 순서. 인덱스로 chunk_id 역참조.
        self._bm25_ids = [c["chunk_id"] for c in self.children]

    def _tokenize(self, text: str) -> list[str]:
        return [t.form for t in self._kiwi.tokenize(text)]

    # ── 개별 검색 ─────────────────────────────────────────────────
    def _bm25_search(self, query: str, top_k: int) -> list[str]:
        import numpy as np

        scores = self._bm25.get_scores(self._tokenize(query))
        top_idx = np.argsort(scores)[::-1][:top_k]
        return [self._bm25_ids[i] for i in top_idx]

    def _dense_search(self, query: str, top_k: int) -> list[str]:
        emb = self._embed_model.encode(
            [query], normalize_embeddings=True
        ).tolist()
        res = self._collection.query(query_embeddings=emb, n_results=top_k)
        return res["ids"][0]

    def _rerank(self, query: str, child_ids: list[str], top_n: int) -> list[str]:
        pairs = [[query, self.child_by_id[cid]["content"]] for cid in child_ids]
        scores = self._reranker.predict(pairs)
        ranked = sorted(zip(child_ids, scores), key=lambda x: x[1], reverse=True)
        return [cid for cid, _ in ranked[:top_n]]

    # ── 통합 검색 ─────────────────────────────────────────────────
    def search(self, query: str, top_n: int = config.RERANK_TOP_N) -> list[dict]:
        """질문 → 관련 parent 청크 리스트 (중복 제거, 관련도 순).

        top_n: 리랭커가 남길 child 수 (기본 config.RERANK_TOP_N). 평가 시 크게 줘서
        Recall@k를 측정할 수 있다.
        """
        bm25_ids = self._bm25_search(query, config.BM25_TOP_K)
        dense_ids = self._dense_search(query, config.DENSE_TOP_K)

        fused = rrf_fuse([bm25_ids, dense_ids])
        candidate_ids = [cid for cid, _ in fused[:config.RRF_TOP_K]]

        reranked_child_ids = self._rerank(query, candidate_ids, top_n)

        # small-to-big: child → parent_id → parent (순서 유지, 중복 제거)
        parents = []
        seen = set()
        for cid in reranked_child_ids:
            pid = self.child_by_id[cid]["parent_id"]
            if pid in seen:
                continue
            seen.add(pid)
            parent = self.parent_map.get(pid)
            if parent:
                parents.append(parent)
        return parents
