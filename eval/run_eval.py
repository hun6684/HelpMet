"""검색 평가: questions.jsonl의 각 질문을 검색기에 넣어 정답 문서를 잘 찾는지 측정.

지표:
  Recall@k = 상위 k개 안에 정답 문서(answer_codes 중 하나)가 있는 질문 비율
  MRR      = 정답 문서가 처음 등장한 순위의 역수 평균 (높을수록 위쪽에서 찾음)

정답 판정: 검색된 parent의 source 앞부분(문서코드, 예 "D-C-7-2026")이
           answer_codes 중 하나와 일치하면 정답.

사용법:
    ./.venv/bin/python eval/run_eval.py
결과: eval/results_baseline.json 저장 + 요약 출력.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpmet import config
from helpmet.retriever import Retriever

EVAL_TOP_K = 5   # 상위 몇 개까지 보고 채점할지


def doc_code(source: str) -> str:
    """source 파일명 → 문서코드 (첫 공백 앞)."""
    return source.replace(".pdf", "").split(" ")[0].strip()


def load_questions():
    path = Path(__file__).parent / "questions.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main():
    questions = load_questions()
    retriever = Retriever()

    results = []
    recall_hits = 0
    mrr_sum = 0.0

    for q in questions:
        parents = retriever.search(q["question"], top_n=EVAL_TOP_K)
        found_codes = [doc_code(p.get("source", "")) for p in parents]
        answers = set(q["answer_codes"])

        # 정답이 처음 등장한 순위 (1부터). 없으면 0.
        rank = 0
        for i, code in enumerate(found_codes, start=1):
            if code in answers:
                rank = i
                break

        hit = rank > 0
        recall_hits += int(hit)
        mrr_sum += (1.0 / rank) if rank else 0.0

        results.append({
            "id": q["id"], "topic": q["topic"], "question": q["question"],
            "answer_codes": q["answer_codes"], "retrieved": found_codes,
            "hit": hit, "rank": rank,
        })

    n = len(questions)
    summary = {
        "config": config.summary(),
        "eval_top_k": EVAL_TOP_K,
        "num_questions": n,
        "recall_at_k": round(recall_hits / n, 3),
        "mrr": round(mrr_sum / n, 3),
    }

    out = Path(__file__).parent / "results_baseline.json"
    out.write_text(json.dumps({"summary": summary, "results": results},
                              ensure_ascii=False, indent=2), encoding="utf-8")

    # 요약 출력
    print("\n" + "=" * 60)
    print(f"질문 수: {n}   |   Recall@{EVAL_TOP_K}: {summary['recall_at_k']}   |   MRR: {summary['mrr']}")
    print("=" * 60)
    print(f"{'ID':>3} {'HIT':>4} {'RANK':>4}  주제")
    for r in results:
        mark = "✓" if r["hit"] else "✗"
        print(f"{r['id']:>3} {mark:>4} {r['rank']:>4}  {r['topic']}")
    print("\n=== 놓친 질문 (검색 실패) ===")
    misses = [r for r in results if not r["hit"]]
    if not misses:
        print("  없음 (전부 top-{} 안에 정답 있음)".format(EVAL_TOP_K))
    for r in misses:
        print(f"  [{r['id']}] {r['topic']}: 기대 {r['answer_codes']} / 검색됨 {r['retrieved']}")
    print(f"\n결과 저장: {out}")


if __name__ == "__main__":
    main()
