import uuid
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct

from load_docs import load_docs
from chunker import chunk_pages
import time
from google.genai import errors

COLLECTION = "fastapi_docs"
MODEL = "gemini-embedding-2"
BATCH_SIZE = 20

load_dotenv()
gemini = genai.Client()
qdrant = QdrantClient(url="http://localhost:6333")


def ensure_collection():
    # TODO: create COLLECTION if it doesn't exist (size 3072, cosine)
    if qdrant.collection_exists(COLLECTION):
        return

    qdrant.create_collection(
        collection_name=COLLECTION,
        vectors_config=VectorParams(size=3072, distance=Distance.COSINE),
    )




def make_id(chunk):
    # TODO: build a key from path, heading and text, return a uuid5 string
    key = f"{chunk['path']}|{chunk['heading']}|{chunk['text']}"
    return str(uuid.uuid5(uuid.NAMESPACE_URL, key))


def find_existing(ids):
    # TODO: return the set of ids already in Qdrant
    points = qdrant.retrieve(
        collection_name=COLLECTION,
        ids=ids,
        with_payload=False,
        with_vectors=False,
    )
    return {str(p.id) for p in points}


def embed(chunks):
    # TODO: one types.Content per chunk, with the document prefix
    # TODO: return a list of vectors, in the same order as chunks

    contents = [
        types.Content(parts=[types.Part.from_text(
            text=f"title: {c['heading']} | text: {c['text']}"
        )])
        for c in chunks
    ]
    response = gemini.models.embed_content(model=MODEL, contents=contents)
    return [e.values for e in response.embeddings]
 


def store(chunks, vectors):
    # TODO: build PointStructs and upsert them
    points = [
        PointStruct(
            id=make_id(c),
            vector=v,
            payload={
                "path": c["path"],
                "heading": c["heading"],
                "chunk_index": c["chunk_index"],
                "text": c["text"],
                "access_level": c["access_level"],
            },
        )
        for c, v in zip(chunks, vectors)
    ]
    qdrant.upsert(collection_name=COLLECTION, points=points)

def main():
    docs_dir = Path(__file__).resolve().parent.parent.parent / "fastapi/docs/en/docs/tutorial"
    chunks = chunk_pages(load_docs(docs_dir, limit=40), docs_dir)

    ensure_collection()

    for c in chunks:
        print(make_id(c), c["path"], "|", c["heading"])

    # TODO: split into new vs existing chunks
    ids = [make_id(c) for c in chunks]
    existing = find_existing(ids)

    new_chunks = [c for c, i in zip(chunks, ids) if i not in existing]
    skipped = len(chunks) - len(new_chunks)
    # TODO: for each batch of new chunks: embed, then store
    for start in range(0, len(new_chunks), BATCH_SIZE):
        batch = new_chunks[start:start + BATCH_SIZE]

        while True:                      # <- new: start of retry block
            try:
                vectors = embed(batch)   # <- your old line, now inside try
                break
            except errors.ClientError as e:
                if e.code != 429:
                    raise
                print("Rate limited, waiting 45s...")
                time.sleep(45)           # <- new: end of retry block

        store(batch, vectors) 
    # update metadata for chunks we skipped (no embedding needed)
    for c, i in zip(chunks, ids):
        if i in existing:
            qdrant.set_payload(
                collection_name=COLLECTION,
                payload={"access_level": c["access_level"]},
                points=[i],
            )
    
    # TODO: print added and skipped counts
    print(f"Added: {len(new_chunks)}, Skipped: {skipped}")
    # TODO (later): delete stale points
    stored = set()
    offset = None
    while True:
        points, offset = qdrant.scroll(
            collection_name=COLLECTION,
            limit=100,
            offset=offset,
            with_payload=False,
            with_vectors=False,
        )
        stored |= {str(p.id) for p in points}
        if offset is None:
            break

    stale = stored - set(ids)
    if stale:
        qdrant.delete(collection_name=COLLECTION, points_selector=list(stale))
    print(f"Deleted: {len(stale)}")
    


if __name__ == "__main__":
    main()