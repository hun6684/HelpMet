"""4단계: 쿼리 재작성 (은어/오타 → 표준어).

RAG 문서는 표준어인데 현장 질문은 은어("아시바"=비계 등)로 들어올 수 있다.
은어로 검색하면 표준어 문서를 못 찾으므로, 검색 전에 질문을 표준어로 정규화한다.

기존 팀은 이 부분을 EEVE 파인튜닝 모델로도, gpt+사전으로도 구현했는데(decisions.md Q9),
리빌드에서는 GPT로 간단히 처리한다. 얇은 예시 사전(JARGON)을 프롬프트에 참고로 주되,
사전에 없어도 LLM이 문맥으로 변환하게 한다.

on/off 가능하게 만들어 나중에 "재작성 효과"를 평가로 비교할 수 있다.
"""
import os

from . import config

# 얇은 예시 사전 (전부 나열하지 않는다. LLM에게 "이런 식"이라는 힌트만.)
JARGON = {
    "아시바": "비계",
    "가다 아시바": "외줄비계",
    "와꾸": "거푸집",
    "공구리": "콘크리트",
    "덴죠": "천장",
    "하바": "폭",
    "기리바리": "버팀대",
    "단도리": "작업 준비/정리",
}

_SYSTEM_PROMPT = """너는 건설 현장 은어, 일본식 외래어, 오타, 줄임말을 표준 건설 용어로 바꾸는 정규화기다.
아래 예시 사전을 우선 참고하되, 발음이 미세하게 다를 수 있고 사전에 없는 은어는 문맥으로 판단해 바꿔라.

[예시 사전]
{jargon}

규칙:
- 변환된 질문만 출력하고 다른 말은 하지 마라.
- 은어가 없으면 원문을 그대로 반환하라.
- 의미를 바꾸지 마라. 용어만 표준어로 교체하라."""


def _client():
    """OpenAI 클라이언트 (지연 생성). .env의 OPENAI_API_KEY 사용."""
    from dotenv import load_dotenv
    from openai import OpenAI

    load_dotenv(config.BASE_DIR / ".env")
    return OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def rewrite_query(query: str, enabled: bool = True) -> str:
    """은어 질문 → 표준어 질문. enabled=False면 원문 그대로(평가 비교용)."""
    if not enabled:
        return query

    jargon_str = "\n".join(f"- {k} → {v}" for k, v in JARGON.items())
    system = _SYSTEM_PROMPT.format(jargon=jargon_str)

    resp = _client().chat.completions.create(
        model=config.LLM_MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": query},
        ],
        temperature=0,
    )
    return resp.choices[0].message.content.strip()
