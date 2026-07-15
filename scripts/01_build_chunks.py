"""1단계 실행: raw_pdfs의 PDF 77개를 parent/child 청크로 변환해 data/chunks에 저장.

사용법:
    PYTHONPATH=src python scripts/01_build_chunks.py

산출물 (문서 1개당 2개):
    data/chunks/<파일stem>_parent.json
    data/chunks/<파일stem>_child.json
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from helpmet import config
from helpmet.chunking import chunk_pdf


def main():
    config.CHUNK_DIR.mkdir(parents=True, exist_ok=True)
    pdfs = sorted(config.RAW_PDF_DIR.glob("*.pdf"))
    if not pdfs:
        print(f"PDF 없음: {config.RAW_PDF_DIR}")
        return

    print(f"총 {len(pdfs)}개 PDF 청킹 시작\n")
    total_parent = total_child = 0
    failed = []

    for i, pdf in enumerate(pdfs, start=1):
        print(f"  [{i}/{len(pdfs)}] {pdf.name} ...", flush=True)  # 처리 전에 먼저 표시
        try:
            parents, children = chunk_pdf(str(pdf))
        except Exception as e:  # 깨진 PDF 등은 건너뛰고 로그
            failed.append((pdf.name, repr(e)))
            print(f"      ✗ 실패 — {e}", flush=True)
            continue

        # 출력 파일명은 안전한 번호(ASCII)로. 한글 NFD 파일명을 파일명에 쓰면
        # macOS(APFS)에서 이름이 망가지는 문제가 있어서다. 실제 문서명은 JSON 내부
        # "source" 필드에 보존된다.
        base = f"{i:03d}"
        (config.CHUNK_DIR / f"{base}_parent.json").write_text(
            json.dumps({"source": pdf.name, "chunks": parents}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (config.CHUNK_DIR / f"{base}_child.json").write_text(
            json.dumps({"source": pdf.name, "chunks": children}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        total_parent += len(parents)
        total_child += len(children)
        print(f"      ✓ parent {len(parents)} / child {len(children)}", flush=True)

    print(f"\n{'='*60}")
    print(f"완료: parent {total_parent}개 / child {total_child}개")
    print(f"처리 {len(pdfs) - len(failed)}개 / 실패 {len(failed)}개")
    for name, err in failed:
        print(f"  실패: {name} — {err}")


if __name__ == "__main__":
    main()
