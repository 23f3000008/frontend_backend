"""Loads the markdown guides in knowledge/ and splits them into chunks for the vector store.

Each guide starts with a small front matter block:

    ---
    title: Finding a mentor
    audience: student            # student, mentor, admin, a comma list, or all
    category: mentors
    ---

and is split at its `## ` headings: one heading is one workflow ("How do I find a mentor?").
A section longer than `chunk_chars` is split again at paragraph boundaries, and each piece
repeats the end of the previous one (`overlap` characters) so no step loses its context.
"""
import hashlib
import os
import re
from dataclasses import dataclass, field

ROLES = ("student", "mentor", "admin")
_FRONT_MATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.S)


@dataclass
class Document:
    source: str  # path relative to the knowledge folder, e.g. "student/finding-mentors.md"
    title: str
    audience: tuple  # roles that may read it
    category: str
    body: str


@dataclass
class Chunk:
    id: str
    text: str  # what is embedded and shown to the model
    metadata: dict = field(default_factory=dict)


def parse_audience(value):
    value = (value or "").strip().lower()
    if value in ("", "all"):
        return ROLES
    roles = tuple(r.strip() for r in value.split(",") if r.strip())
    unknown = [r for r in roles if r not in ROLES]
    if unknown:
        raise ValueError(f"Unknown audience {unknown}; use {', '.join(ROLES)} or all")
    return roles


def parse_document(text, source):
    m = _FRONT_MATTER.match(text)
    if not m:
        raise ValueError(f"{source}: missing front matter (--- title / audience / category ---)")
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip().lower()] = value.strip()
    if not meta.get("title"):
        raise ValueError(f"{source}: front matter needs a title")
    return Document(
        source=source,
        title=meta["title"],
        audience=parse_audience(meta.get("audience")),
        category=meta.get("category", "general"),
        body=text[m.end():].strip(),
    )


def load_documents(folder):
    """Every *.md file under `folder`, sorted by path so the index is reproducible."""
    docs = []
    for root, _, files in os.walk(folder):
        for name in files:
            if name.endswith(".md"):
                path = os.path.join(root, name)
                source = os.path.relpath(path, folder).replace(os.sep, "/")
                with open(path, encoding="utf-8") as f:
                    docs.append(parse_document(f.read(), source))
    return sorted(docs, key=lambda d: d.source)


def _sections(body):
    """[(heading, text)]; text before the first `## ` heading gets the heading ''."""
    parts = re.split(r"^## +(.+?)\s*$", body, flags=re.M)
    sections = []
    if parts[0].strip():
        sections.append(("", parts[0].strip()))
    for i in range(1, len(parts), 2):
        sections.append((parts[i].strip(), parts[i + 1].strip()))
    return sections


def split_text(text, max_chars, overlap):
    """Split at blank lines into pieces of at most ~max_chars, each starting with the last
    `overlap` characters of the previous piece. A single paragraph longer than max_chars
    is kept whole rather than cut mid-sentence."""
    if len(text) <= max_chars:
        return [text]
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    pieces, current = [], ""
    for p in paragraphs:
        if current and len(current) + len(p) + 2 > max_chars:
            pieces.append(current)
            tail = current[-overlap:] if overlap else ""
            # start the overlap at a word boundary
            tail = tail[tail.find(" ") + 1:] if " " in tail else tail
            current = (tail + "\n\n" + p) if tail else p
        else:
            current = f"{current}\n\n{p}" if current else p
    if current:
        pieces.append(current)
    return pieces


def chunk_documents(docs, max_chars=1200, overlap=200):
    chunks = []
    for doc in docs:
        for s_idx, (heading, text) in enumerate(_sections(doc.body)):
            workflow = heading or doc.title
            for p_idx, piece in enumerate(split_text(text, max_chars, overlap)):
                chunk_id = f"{doc.source}#{s_idx}.{p_idx}"
                chunks.append(Chunk(
                    id=chunk_id,
                    # The title and heading travel with the text: they carry most of the meaning
                    # for retrieval ("How do I cancel a mentorship request?").
                    text=f"{doc.title}: {workflow}\n\n{piece}",
                    metadata={
                        "source": doc.source,
                        "title": doc.title,
                        "workflow": workflow,
                        "category": doc.category,
                        "audience": ",".join(doc.audience),
                        # one boolean per role: Chroma filters on scalar metadata
                        **{f"role_{r}": r in doc.audience for r in ROLES},
                    },
                ))
    return chunks


def fingerprint(chunks, *settings):
    """Changes whenever a guide, the chunking or the embedding model changes: the index is rebuilt."""
    h = hashlib.sha256()
    for s in settings:
        h.update(str(s).encode())
    for c in chunks:
        h.update(c.id.encode())
        h.update(c.text.encode())
        h.update(c.metadata["audience"].encode())
    return h.hexdigest()[:16]
