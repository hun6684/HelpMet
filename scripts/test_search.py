"""3단계 검증: LLM 없이 검색만 돌려서 결과 확인.

사용법:
    ./.venv/bin/python scripts/test_search.py "안전대는 몇 미터 이상에서 착용?"
    ./.venv/bin/python scripts/test_search.py          # 기본 예시 질문들 실행
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from helpmet.retriever import Retriever

DEFAULT_QUERIES = [
    "안전대는 몇 미터 이상에서 착용해야 하나?",
    "비계 설치 시 작업발판 안전 기준",
    "굴착면 안전 기울기 기준",
    "용접 작업 시 화재 예방 조치",
]


def main():
    queries = [" ".join(sys.argv[1:])] if len(sys.argv) > 1 else DEFAULT_QUERIES

    retriever = Retriever()

    for q in queries:
        print("\n" + "=" * 70)
        print(f"질문: {q}")
        print("=" * 70)
        parents = retriever.search(q)
        if not parents:
            print("  (검색 결과 없음)")
            continue
        for i, p in enumerate(parents, start=1):
            loc = " > ".join(x for x in [p.get("depth_1"), p.get("depth_2"), p.get("depth_3")] if x)
            print(f"\n[{i}] 출처: {p.get('source')}")
            print(f"    위치: {loc or '(없음)'}")
            snippet = p.get("content", "").replace("\n", " ")[:150]
            print(f"    내용: {snippet}...")


if __name__ == "__main__":
    main()
