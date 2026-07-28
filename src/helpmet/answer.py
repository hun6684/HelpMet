"""5단계: 답변 생성 (전 부품 조립).

파이프라인 (단일 질문 → 답변, 멀티턴·도구·에이전트 없음):
    질문
     → rewrite_query (은어 → 표준어)      [query_rewrite.py]
     → retriever.search (관련 parent 문서) [retriever.py]
     → GPT로 답변 생성 (검색 문서에 근거)
     → 출처 포함 답변 반환

기존의 LangGraph 에이전트·날씨·human_assist는 1차 프로토타입에서 제외(decisions.md).
"""
import os

from . import config
from .query_rewrite import rewrite_query

SYSTEM_PROMPT = """당신은 20년차 건설현장 안전 규정 전문가입니다.
50억 미만 중소규모 공사현장의 현장소장에게 안전에 관해 조언합니다.
현장소장은 안전 전문가가 아니므로, 애매한 답변을 피하고 명확하게 답하세요.

반드시 아래 [검색된 안전규정]에 근거해서만 답변하세요.
검색 내용에 없는 내용은 지어내지 말고, "제공된 규정에서 찾을 수 없습니다"라고 답하세요.
답변 끝에는 근거가 된 출처(문서명)를 밝히세요."""


def _client():
    from dotenv import load_dotenv
    from openai import OpenAI

    load_dotenv(config.BASE_DIR / ".env")
    return OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def _build_context(parents: list[dict]) -> str:
    """검색된 parent 문서들 → LLM에 넣을 컨텍스트 문자열."""
    blocks = []
    for i, p in enumerate(parents, start=1):
        loc = " > ".join(x for x in [p.get("depth_1"), p.get("depth_2"), p.get("depth_3")] if x)
        blocks.append(
            f"[문서 {i}] 출처: {p.get('source')}"
            + (f" / {loc}" if loc else "")
            + f"\n{p.get('content', '')}"
        )
    return "\n\n".join(blocks)


def answer(query: str, retriever, rewrite: bool = True, verbose: bool = False) -> dict:
    """질문 → 답변. retriever는 미리 로드된 Retriever 인스턴스.

    반환: {"query", "rewritten", "answer", "sources"}
    """
    rewritten = rewrite_query(query, enabled=rewrite)
    if verbose and rewritten != query:
        print(f"[은어 변환] {query} → {rewritten}")

    parents = retriever.search(rewritten)
    if not parents:
        return {
            "query": query, "rewritten": rewritten,
            "answer": "제공된 규정에서 관련 내용을 찾을 수 없습니다.", "sources": [],
        }

    context = _build_context(parents)
    resp = _client().chat.completions.create(
        model=config.LLM_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"[검색된 안전규정]\n{context}\n\n[질문]\n{query}"},
        ],
        temperature=0.2,
    )
    sources = list(dict.fromkeys(p.get("source") for p in parents))  # 중복 제거, 순서 유지
    return {
        "query": query, "rewritten": rewritten,
        "answer": resp.choices[0].message.content.strip(), "sources": sources,
    }
