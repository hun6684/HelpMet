"""5단계 실행: 터미널에서 챗봇에게 질문하기 (전 파이프라인 end-to-end).

사용법:
    ./.venv/bin/python scripts/03_ask.py "아시바 몇 미터 이상에서 작업해?"
    ./.venv/bin/python scripts/03_ask.py          # 대화형 (질문 반복 입력)

옵션:
    --no-rewrite   은어 변환 끄고 원문으로 검색 (재작성 효과 비교용)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from helpmet.answer import answer
from helpmet.retriever import Retriever


def run_one(query: str, retriever, rewrite: bool):
    result = answer(query, retriever, rewrite=rewrite, verbose=True)
    print("\n" + "-" * 60)
    print(result["answer"])
    print("-" * 60)
    print("출처:", ", ".join(result["sources"]) or "(없음)")
    print()


def main():
    args = [a for a in sys.argv[1:] if a != "--no-rewrite"]
    rewrite = "--no-rewrite" not in sys.argv

    print("챗봇 준비 중... (모델 로딩)")
    retriever = Retriever()

    if args:  # 질문이 인자로 주어짐 → 한 번 실행
        run_one(" ".join(args), retriever, rewrite)
        return

    # 대화형 모드
    print("\n질문을 입력하세요 (종료: 빈 줄 또는 Ctrl+C)\n")
    while True:
        try:
            q = input("질문> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n종료")
            break
        if not q:
            break
        run_one(q, retriever, rewrite)


if __name__ == "__main__":
    main()
