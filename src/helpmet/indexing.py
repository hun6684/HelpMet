"""2단계: child 청크를 bge-m3로 임베딩해 ChromaDB에 적재.

- child 청크만 임베딩 (검색용). parent는 임베딩하지 않고 parent_map(JSON)으로만 저장
  → 검색 후 parent_id로 부모 본문을 꺼내는 small-to-big용.
- 임베딩 텍스트 = "depth_1 depth_2 depth_3 content" (맥락 포함).
- 메타데이터는 검색·출처에 실제 쓰는 것만 저장 (태깅 필드 없음).
- Apple Silicon(M4)이면 MPS(GPU) 가속을 자동 사용.
"""
import json

from . import config

# 무거운 라이브러리(torch, sentence-transformers, chromadb)는 함수 안에서 지연 임포트한다.
# (청킹 등 다른 단계에서 helpmet을 임포트할 때 불필요한 로딩을 피하고,
#  설치 전에도 모듈 임포트 자체는 되게 하려고.)


def get_device() -> str:
    """M4 GPU(MPS) 우선, 없으면 CPU."""
    import torch

    if torch.backends.mps.is_available():
        return "mps"
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


def load_model():
    """bge-m3 임베딩 모델 로드 (config.EMBEDDING_MODEL)."""
    from sentence_transformers import SentenceTransformer

    device = get_device()
    print(f"임베딩 모델 로드: {config.EMBEDDING_MODEL} (device={device})")
    model = SentenceTransformer(config.EMBEDDING_MODEL, device=device)
    # 긴 시퀀스로 인한 MPS 메모리 폭발 방지 (child는 짧아 512로 충분)
    model.max_seq_length = config.EMBED_MAX_SEQ_LENGTH
    return model


def embed_text_of(chunk: dict) -> str:
    """임베딩에 넣을 텍스트: depth 계층 + 본문 (맥락 포함)."""
    parts = [chunk.get("depth_1", ""), chunk.get("depth_2", ""),
             chunk.get("depth_3", ""), chunk.get("content", "")]
    return " ".join(p for p in parts if p).strip()


def load_child_chunks() -> list[dict]:
    """data/chunks/*_child.json 전부 로드."""
    children = []
    for path in sorted(config.CHUNK_DIR.glob("*_child.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        children.extend(data["chunks"])
    return children


def build_parent_map() -> dict:
    """data/chunks/*_parent.json → {parent chunk_id: parent chunk}. JSON으로도 저장."""
    parent_map = {}
    for path in sorted(config.CHUNK_DIR.glob("*_parent.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for chunk in data["chunks"]:
            parent_map[chunk["chunk_id"]] = chunk
    out = config.CHUNK_DIR / "parent_map.json"
    out.write_text(json.dumps(parent_map, ensure_ascii=False), encoding="utf-8")
    print(f"parent_map 저장: {out.name} ({len(parent_map)}개)")
    return parent_map


def _metadata_of(chunk: dict) -> dict:
    """Chroma 메타데이터 (str/int/float/bool만 허용, None·list 금지)."""
    return {
        "parent_id": chunk.get("parent_id", ""),
        "source": chunk.get("source", ""),
        "title": chunk.get("title", "") or "",
        "year": int(chunk["year"]) if chunk.get("year") else 0,
        "depth_1": chunk.get("depth_1", ""),
        "depth_2": chunk.get("depth_2", ""),
        "depth_3": chunk.get("depth_3", ""),
    }


def build_index(embed_batch: int = config.EMBED_BATCH, add_batch: int = 1000):
    """child 청크를 임베딩해 ChromaDB 컬렉션에 적재. parent_map도 함께 생성."""
    import chromadb

    children = load_child_chunks()
    build_parent_map()
    print(f"child 청크 {len(children)}개 인덱싱 시작")

    model = load_model()
    texts = [embed_text_of(c) for c in children]

    # 임베딩 (bge는 normalize + cosine 권장)
    print("임베딩 계산 중... (진행바 표시)")
    embeddings = model.encode(
        texts,
        batch_size=embed_batch,
        show_progress_bar=True,
        normalize_embeddings=True,
    ).tolist()

    # ChromaDB: 기존 컬렉션 있으면 새로 만들기 위해 초기화
    client = chromadb.PersistentClient(path=str(config.CHROMA_DIR))
    try:
        client.delete_collection(config.COLLECTION_NAME)
    except Exception:
        pass
    collection = client.create_collection(
        config.COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},   # 정규화 임베딩 → 코사인 거리
    )

    ids = [c["chunk_id"] for c in children]
    metadatas = [_metadata_of(c) for c in children]

    # 배치로 적재 (Chroma 최대 배치 제한 회피)
    total = len(ids)
    for i in range(0, total, add_batch):
        j = min(i + add_batch, total)
        collection.add(
            ids=ids[i:j],
            embeddings=embeddings[i:j],
            documents=texts[i:j],
            metadatas=metadatas[i:j],
        )
        print(f"  적재 {j}/{total}")

    print(f"\n완료: 컬렉션 '{config.COLLECTION_NAME}'에 {collection.count()}개 적재됨")
    return collection
