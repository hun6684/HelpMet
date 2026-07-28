"""PDF → parent/child 이중 청킹.

KOSHA GUIDE 지침 PDF를 pdfplumber로 읽어:
  1) 노이즈/부록 페이지 제거
  2) 목차(heading) 경계로 parent 청크(답변용) 생성
  3) parent를 항목 단위로 쪼갠 child 청크(검색용) 생성 — parent_id로 연결 (small-to-big)
  4) 표는 별도 parent 청크로

기존 로직을 그대로 따르되, 검색에서 안 쓰였던 태깅 필드
(category/task/space/keyword)는 제거했다. depth_1/2/3는 임베딩 텍스트·출처에
실제로 쓰이므로 유지.
"""
import hashlib
import re
from pathlib import Path

import pdfplumber

from . import config

# ── 노이즈 제거 규칙 ──────────────────────────────────────────────
# 줄 단위로 지울 것: KOSHA 헤더, 문서번호, 페이지번호, 그림/표 캡션, 목차, 개정이력 등
noise_patterns = [
    re.compile(r"^kosha\s+guide", re.I),
    re.compile(r"^d\s*[–-]\s*c\s*[–-]\s*\d", re.I),
    re.compile(r"^-\s*\d+\s*-$"),
    re.compile(r"^<(그림|표)\s*\d+"),
    re.compile(r"^(그림|표)\s*\d+[\s.]"),
    re.compile(r"^목\s*차$"),
    re.compile(r"^기술지원규정\s*(개정\s*이력|의\s*개요)"),
    re.compile(r"^(□|◦|○)\s*(개정|제정|관련규격|공표|제정자)"),
    re.compile(r"^<부록"),
]

# 페이지 전체를 스킵할 것: 부록/개정이력/개요/제정이유 페이지
skip_page_pattern = re.compile(
    r"(^<부록|^기술지원규정\s*개정\s*이력|^기술지원규정의\s*개요"
    r"|^제안개요|^심의개요|^ⅰ\.\s*제정이유|^ⅱ\.\s*제정)",
    re.I | re.M,
)


def is_noise(line: str) -> bool:
    s = line.strip()
    return (
        len(s) <= 2
        or s.count("·") >= 5
        or s.count("…") >= 3
        or any(p.search(s) for p in noise_patterns)
    )


def should_skip_page(text: str) -> bool:
    return bool(skip_page_pattern.search(text))


# ── 목차(heading) 파싱 ────────────────────────────────────────────
# "7", "7.1", "7.1.1" 처럼 숫자로 시작하는 줄을 헤딩으로. 점 개수로 depth 결정.
heading_pattern = re.compile(
    r"^(?P<num>\d{1,2}(?:\.\d{1,2}){0,2})\.?\s+(?P<title>.+)$"
)


def parse_heading(line: str):
    m = heading_pattern.match(line.strip())
    if not m:
        return None
    num = m.group("num")
    title = m.group("title").strip()
    depth = num.count(".") + 1
    if len(title) < 2 or depth > config.MAX_DEPTH:
        return None
    return depth, num, title


# ── 항목 단위 child 분할 ──────────────────────────────────────────
# "(1)", "(가)", "①", "가. " 같은 항목 시작 패턴에서 끊는다.
item_pattern = re.compile(
    r"^(\(\d+\)|\([가-힣]\)|[①②③④⑤⑥⑦⑧⑨⑩]|[가-힣]\.\s)"
)


def split_into_children(content: str) -> list[str]:
    lines = content.splitlines()
    children: list[str] = []
    current: list[str] = []

    for line in lines:
        if item_pattern.match(line.strip()) and current:
            text = "\n".join(current).strip()
            if len(text) >= config.MIN_CHUNK_LENGTH:
                children.append(text)
            current = [line]
        else:
            current.append(line)

    if current:
        text = "\n".join(current).strip()
        if len(text) >= config.MIN_CHUNK_LENGTH:
            children.append(text)

    # 항목이 하나도 안 잡히면 부모 전체를 자식 하나로.
    return children if children else [content]


# ── 파일명에서 제목·연도 추출 ─────────────────────────────────────
year_pattern = re.compile(r"(20\d{2}|19\d{2})")


def parse_filename(filename: str):
    stem = Path(filename).stem
    ym = year_pattern.search(stem)
    year = int(ym.group()) if ym else None
    title = re.sub(r"^[A-Za-z0-9\s\-_]+(?=\s|[가-힣])", "", stem).strip()
    title = title.replace("_", " ").strip() or stem
    return title, year


def make_chunk_id(source: str, index: int) -> str:
    return hashlib.md5(f"{Path(source).stem}_{index}".encode()).hexdigest()[:12]


# ── PDF 추출 ──────────────────────────────────────────────────────
def _table_to_content(table) -> str:
    """추출된 표 하나 → '헤더: 값' 텍스트 (조건 안 맞으면 빈 문자열)."""
    if not table or len(table) < 2:
        return ""
    header = [str(c or "").strip() for c in table[0]]
    lines = []
    for row in table[1:]:
        for i, cell in enumerate(row):
            cell_text = str(cell or "").strip()
            if cell_text and i < len(header) and header[i]:
                lines.append(f"{header[i]}: {cell_text}")
    content = "\n".join(lines)
    if len(content) < 50:
        return ""
    if any(p.search(content) for p in noise_patterns):
        return ""
    return content


def extract_pdf(pdf_path: str):
    """PDF를 한 번만 열어 (정제된 줄, 표) 를 함께 추출한다.

    반환: (lines, tables)
      lines  = [(page_num, 줄), ...]
      tables = [{"page": page_num, "content": ...}, ...]

    기존엔 lines/tables를 각각 별도로 PDF를 열어 두 번 파싱했으나,
    같은 PDF를 두 번 분석하는 낭비라 한 번의 순회로 합쳤다.
    """
    lines: list[tuple[int, str]] = []
    tables: list[dict] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            if should_skip_page(text):
                continue
            # 텍스트 줄
            for line in text.splitlines():
                clean = line.strip()
                if clean and not is_noise(clean):
                    lines.append((page_num, clean))
            # 표
            for table in page.extract_tables():
                content = _table_to_content(table)
                if content:
                    tables.append({"page": page_num, "content": content})
    return lines, tables


# ── 청크 조립 ─────────────────────────────────────────────────────
def _base_fields(filename: str, title: str, year, d1: str, d2: str, d3: str) -> dict:
    return {
        "source": filename,
        "title": title,
        "year": year,
        "status": "Active",
        "depth_1": d1,
        "depth_2": d2,
        "depth_3": d3,
    }


def build_chunks(lines, tables, pdf_path: str):
    """추출된 줄/표 → (parent_chunks, child_chunks)."""
    filename = Path(pdf_path).name
    title, year = parse_filename(filename)

    parent_chunks: list[dict] = []
    child_chunks: list[dict] = []

    current_headings = {1: ("", ""), 2: ("", ""), 3: ("", "")}
    body_lines: list[str] = []
    chunk_index = 0

    def save_chunk():
        nonlocal chunk_index
        content = "\n".join(body_lines).strip()
        if len(content) < config.MIN_CHUNK_LENGTH:
            return

        d1 = f"{current_headings[1][0]} {current_headings[1][1]}".strip()
        d2 = f"{current_headings[2][0]} {current_headings[2][1]}".strip()
        d3 = f"{current_headings[3][0]} {current_headings[3][1]}".strip()

        chunk_index += 1
        parent_id = make_chunk_id(pdf_path, chunk_index)

        parent_chunks.append({
            "chunk_id": parent_id,
            "chunk_type": "parent",
            **_base_fields(filename, title, year, d1, d2, d3),
            "content": content,
        })

        for child_content in split_into_children(content):
            chunk_index += 1
            child_chunks.append({
                "chunk_id": make_chunk_id(pdf_path, chunk_index),
                "chunk_type": "child",
                "parent_id": parent_id,
                **_base_fields(filename, title, year, d1, d2, d3),
                "content": child_content,
            })

    for _, line in lines:
        heading = parse_heading(line)
        if heading:
            save_chunk()
            body_lines = []
            depth, num, t = heading
            current_headings[depth] = (num, t)
            for d in range(depth + 1, 4):
                current_headings[d] = ("", "")
        else:
            body_lines.append(line)

    save_chunk()

    # 표는 parent 청크로만 (child 분할 안 함)
    for table in tables:
        chunk_index += 1
        parent_chunks.append({
            "chunk_id": make_chunk_id(pdf_path, chunk_index),
            "chunk_type": "parent",
            **_base_fields(filename, title, year, "[표]", "", ""),
            "content": table["content"],
        })

    return parent_chunks, child_chunks


def chunk_pdf(pdf_path: str):
    """PDF 하나 → (parent_chunks, child_chunks)."""
    lines, tables = extract_pdf(pdf_path)
    return build_chunks(lines, tables, pdf_path)
