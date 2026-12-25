from pathlib import Path
from load_docs import load_docs   # adjust the import if your layout differs
import re


def split_long(body: str , max_length: int=1500)->list[str]:

    if len(body) <= max_length:
        return [body]

    blocks = []
    current_block = []
    in_code = False

    for line in body.splitlines():
        # Check for code block start/end
        if line.strip().startswith("```"):
            in_code = not in_code
            current_block.append(line)
            continue

        if not in_code and not line.strip():
            content = "\n".join(current_block).strip()
            if content:
                blocks.append(content)
            current_block = []
            continue

        current_block.append(line)

        # Save the last block
    content = "\n".join(current_block).strip()
    if content:
        blocks.append(content)

    pieces= []
    current_piece = ""

    for block in blocks:
        if not current_piece:
            current_piece = block
        elif len(current_piece) + len(block) + 2 <= max_length:
            current_piece += "\n\n" + block 
        else:
            if current_piece:
                pieces.append(current_piece)
                current_piece = block

    if current_piece:
        pieces.append(current_piece)

    return pieces
    




def split_by_headings(text: str, page_title: str) -> list[dict]:
    sections = []
    current_heading = page_title
    current_h2=page_title
    current_lines = []
    in_code = False

    for line in text.splitlines():
        # TODO 1: if the line starts with three backticks, flip in_code
        if line.strip().startswith("```"):
            in_code = not in_code
            current_lines.append(line)
            continue 

            # Skip page title, but only outside code blocks
        if not in_code and line.startswith("# "):
            continue       

        # TODO 2: if in_code is False AND the line starts with "## " or "### ",
        #         save the section collected so far, then start a new one
        #         (the new heading is the line without the "#" signs, cleaned)
        if not in_code and line.startswith(("## ", "### ")):
            body = "\n".join(current_lines).strip()
            if body:  # save the previous section if it exists
                sections.append({
                    "heading": current_heading,
                    "body": body
                })
            heading = line.lstrip("# ").strip()
            heading = re.sub(r"\s*\{\s*#[^}]+\}", "", heading).strip()
            if line.startswith("### "):
                current_heading = f"{current_h2} > {heading}"

            elif line.startswith("## "):
                current_h2 = heading
                current_heading = heading 
            current_lines = []  # IMPORTANT: clear previous section's content
            continue  # skip to the next line
        # TODO 3: otherwise add the line to current_lines
        current_lines.append(line)

    # TODO 4: after the loop, save the last section
    body = "\n".join(current_lines).strip()

    if body:
        sections.append({
            "heading": current_heading,
            "body": body
        })
    return sections


def chunk_pages(pages, docs_dir, max_length=1500):
    all_chunks = []
    for page in pages:
        rel_path = rel_path = Path(page["path"]).relative_to(docs_dir.relative_to(docs_dir.parents[3])).as_posix()
        sections = split_by_headings(page["text"], page["title"])
        for section in sections:
            pieces = split_long(section["body"], max_length)
            for i, piece in enumerate(pieces):
                chunk = {
                    "path": rel_path,
                    "heading": section["heading"],
                    "chunk_index": i,
                    "text": f"{section['heading']}\n\n{piece}",
                    "access_level": "public",
                }
                all_chunks.append(chunk)



    return all_chunks


if __name__ == "__main__":
    docs_dir = Path(__file__).resolve().parent.parent.parent / "fastapi/docs/en/docs/tutorial"
    pages = load_docs(docs_dir, limit=40)

    chunks = chunk_pages(pages, docs_dir, max_length=1500)
    lengths = [len(chunk["text"]) for chunk in chunks]
    print(f"Total chunks: {len(chunks)}")
    print(f"Average chunk length: {sum(lengths) / len(lengths):.2f} characters")
    print(f"Min length: {min(lengths)}")
    print(f"Max length: {max(lengths)}")
    print(f"Chunks over 1500: {sum(1 for n in lengths if n > 1500)}")

    for c in (chunks[0], chunks[len(chunks) // 2], chunks[-1]):
        print(c["path"], "|", c["heading"])

    from collections import Counter

    keys = Counter((c["path"], c["heading"], c["chunk_index"]) for c in chunks)
    dups = {k: n for k, n in keys.items() if n > 1}
    print("Duplicate keys:", len(dups))
    for k in list(dups)[:5]:
        print(k, dups[k])



  
