"""2단계 실행: child 청크를 bge-m3로 임베딩해 ChromaDB에 적재.

사전 준비:
    ./.venv/bin/pip install -r requirements.txt   # torch, sentence-transformers, chromadb 등

사용법:
    ./.venv/bin/python scripts/02_build_index.py

최초 실행 시 bge-m3 모델(~2.2GB)을 다운로드하므로 시간이 걸린다.
M4의 MPS(GPU)를 자동 사용한다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from helpmet.indexing import build_index


if __name__ == "__main__":
    build_index()
