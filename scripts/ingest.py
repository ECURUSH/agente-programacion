"""Ingesta de la base de conocimiento: PDF -> limpieza -> chunks -> embeddings -> pgvector.

Uso:
    python -m scripts.ingest --dry-run      # solo extrae y trocea (no usa claves ni base de datos)
    python -m scripts.ingest                # ingesta completa; se puede reanudar si se corta
"""
import argparse
import os
import re
import subprocess
import time
import unicodedata
from collections import Counter
from pathlib import Path

from langchain_text_splitters import RecursiveCharacterTextSplitter

# --- Decisiones de chunking (justificadas en el README) ---
CHUNK_SIZE = 1000      # ~250-300 tokens: suficiente para una explicación + su ejemplo de código
CHUNK_OVERLAP = 150    # 15 %: evita cortar una idea o un bloque de código justo en el borde
SEPARATORS = ["\n\n", "\n", ". ", " ", ""]
MIN_CHUNK_CHARS = 80   # descarta fragmentos casi vacíos (encabezados sueltos, páginas de transición)

BATCH_SIZE = 40
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def extract_pages(pdf_path: Path) -> list[str]:
    """Texto por página usando pypdf (multiplataforma, sin depender de poppler)."""
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    return [(page.extract_text() or "") for page in reader.pages]


def _norm(line: str) -> str:
    return re.sub(r"\d+", "#", line.strip().lower())


def detect_boilerplate(pages: list[str]) -> set[str]:
    """Encabezados y pies repetidos: líneas de los bordes (3 primeras y 3 últimas) que se repiten en >=10 % de las páginas."""
    counter: Counter[str] = Counter()
    for text in pages:
        lines = [ln for ln in text.splitlines() if ln.strip()]
        edge = lines[:3] + lines[-3:]
        counter.update({_norm(ln) for ln in edge if 6 <= len(ln.strip()) <= 120})
    threshold = max(8, int(0.10 * len(pages)))
    return {line for line, n in counter.items() if n >= threshold}


def clean_page(text: str, boilerplate: set[str]) -> str:
    text = text.replace("\x00", "")  # Postgres no admite NUL
    text = text.replace("ı\u0301", "í")  # i sin punto + acento suelto (apuntes de C++)
    text = unicodedata.normalize("NFC", text)
    lines = text.splitlines()
    non_empty = [i for i, ln in enumerate(lines) if ln.strip()]
    edge_idx = set(non_empty[:3] + non_empty[-3:])
    kept = []
    for i, ln in enumerate(lines):
        if i in edge_idx and (re.fullmatch(r"\s*\d{1,4}\s*", ln) or _norm(ln) in boilerplate):
            continue
        indent = re.match(r"[ \t]*", ln).group().replace("\t", "  ")
        kept.append(indent + re.sub(r"[ \t]+", " ", ln.strip()))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()


def build_chunks(pdf_path: Path) -> list[dict]:
    pages = extract_pages(pdf_path)
    boilerplate = detect_boilerplate(pages)
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP, separators=SEPARATORS
    )
    chunks = []
    for page_no, raw in enumerate(pages, start=1):
        text = clean_page(raw, boilerplate)
        if len(text) < MIN_CHUNK_CHARS:
            continue
        # Se trocea página a página para poder citar la página exacta.
        for idx, piece in enumerate(splitter.split_text(text)):
            piece = piece.strip()
            if len(piece) >= MIN_CHUNK_CHARS:
                chunks.append({"source": pdf_path.name, "page": page_no, "chunk_idx": idx, "content": piece})
    return chunks


def embed_with_retry(texts: list[str]) -> list[list[float]]:
    from core.embeddings import embed_documents

    delay = 30
    for _ in range(6):
        try:
            return embed_documents(texts)
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)
            if "429" in msg or "RESOURCE_EXHAUSTED" in msg or "quota" in msg.lower():
                print(f"   límite de la API alcanzado; reintento en {delay}s")
                time.sleep(delay)
                delay = min(delay * 2, 120)
            else:
                raise
    raise RuntimeError("Se agotaron los reintentos por límite de la API")


def ingest(chunks: list[dict]) -> None:
    from core.db import get_pool, to_vector_literal

    pool = get_pool()
    sleep_s = float(os.getenv("EMBED_SLEEP_SECONDS", "20"))
    for source in sorted({c["source"] for c in chunks}):
        mine = [c for c in chunks if c["source"] == source]
        with pool.connection() as conn:
            rows = conn.execute(
                "select page, chunk_idx from documents where source = %s", (source,)
            ).fetchall()
        done = {(r["page"], r["chunk_idx"]) for r in rows}
        todo = [c for c in mine if (c["page"], c["chunk_idx"]) not in done]
        print(f"{source}: {len(mine)} fragmentos, {len(todo)} pendientes")
        for start in range(0, len(todo), BATCH_SIZE):
            batch = todo[start : start + BATCH_SIZE]
            vectors = embed_with_retry([c["content"] for c in batch])
            with pool.connection() as conn:
                with conn.cursor() as cur:
                    cur.executemany(
                        "insert into documents (source, page, chunk_idx, content, embedding) "
                        "values (%s, %s, %s, %s, %s::vector) on conflict do nothing",
                        [
                            (c["source"], c["page"], c["chunk_idx"], c["content"], to_vector_literal(v))
                            for c, v in zip(batch, vectors)
                        ],
                    )
            print(f"   {min(start + BATCH_SIZE, len(todo))}/{len(todo)}")
            time.sleep(sleep_s)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="solo extraer y trocear")
    args = parser.parse_args()

    pdfs = sorted(DATA_DIR.glob("*.pdf"))
    if not pdfs:
        raise SystemExit(f"No hay PDFs en {DATA_DIR}")

    all_chunks: list[dict] = []
    for pdf in pdfs:
        chunks = build_chunks(pdf)
        sizes = [len(c["content"]) for c in chunks]
        print(f"{pdf.name}: {len(chunks)} fragmentos (media {sum(sizes) // max(len(sizes), 1)} caracteres)")
        all_chunks.extend(chunks)
    print(f"TOTAL: {len(all_chunks)} fragmentos")

    if args.dry_run:
        sample = all_chunks[len(all_chunks) // 2]
        print(f"\nEjemplo ({sample['source']}, pág. {sample['page']}):\n{sample['content']}")
        return
    ingest(all_chunks)
    print("✔ Ingesta terminada")


if __name__ == "__main__":
    main()
