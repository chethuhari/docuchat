"""
rag.py - Retrieval-Augmented Generation (RAG) pipeline for DocuChat.

Four simple steps:
1. extract_pdf_pages()   -> Read text from a PDF, page by page.
2. chunk_pages()         -> Split long page text into small overlapping chunks.
3. retrieve_top_chunks() -> Rank chunks with TF-IDF + Cosine Similarity.
4. generate_answer()     -> Send top chunks + question to Google Gemini API.
"""

import json
import math
import re
from collections import Counter

import requests
from pypdf import PdfReader

# Common English words that add little search meaning
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "but", "by",
    "can", "could", "did", "do", "does", "for", "from", "get", "give", "had",
    "has", "have", "he", "her", "him", "his", "how", "i", "if", "in", "into",
    "is", "it", "its", "me", "more", "my", "no", "not", "of", "on", "or",
    "our", "she", "should", "so", "some", "tell", "than", "that", "the",
    "their", "them", "then", "there", "these", "they", "this", "to", "us",
    "was", "we", "were", "what", "when", "where", "which", "who", "why",
    "will", "with", "would", "you", "your",
}

# Helpful words that signal the user wants an overview of the document
SUMMARY_WORDS = {"summary", "summarize", "summarise", "overview", "topics"}


def _clean_text(text):
    """Collapse messy PDF spaces/newlines into clean readable text."""
    if not text:
        return ""
    text = text.replace("\x00", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def extract_pdf_pages(pdf_path):
    """
    Extract text from every page of a PDF file.

    Returns:
        (total_pages, pages) where pages is a list of (page_number, text) tuples.
        Raises ValueError if the PDF has no readable text (e.g., scanned images).
    """
    reader = PdfReader(pdf_path)
    total_pages = len(reader.pages)
    pages = []

    for index, page in enumerate(reader.pages, start=1):
        raw_text = page.extract_text() or ""
        cleaned = _clean_text(raw_text)
        if cleaned:
            pages.append((index, cleaned))

    if not pages:
        raise ValueError(
            "No readable text found in this PDF. "
            "Scanned image-only PDFs require OCR before uploading."
        )

    return total_pages, pages


def chunk_pages(pages, chunk_size=800, chunk_overlap=150):
    """
    Split each page's text into overlapping chunks while keeping page_number.

    Overlap helps keep sentences connected even when a split happens mid-idea.
    """
    if chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size.")

    chunks = []
    chunk_index = 0

    for page_number, text in pages:
        start = 0
        text_length = len(text)

        while start < text_length:
            end = min(start + chunk_size, text_length)

            # Try to end neatly on a space so we do not cut a word in half
            if end < text_length:
                last_space = text.rfind(" ", start, end)
                if last_space > start + (chunk_size // 2):
                    end = last_space

            piece = text[start:end].strip()
            if piece:
                chunks.append({
                    "chunk_index": chunk_index,
                    "page_number": page_number,
                    "content": piece,
                })
                chunk_index += 1

            # Stop once we reached the end of this page
            if end >= text_length:
                break

            # Step forward, keeping some overlapping text from the previous chunk
            next_start = max(end - chunk_overlap, start + 1)
            start = next_start

    return chunks


def _tokenize(text):
    """Lowercase text, split into alphanumeric words, and remove stopwords."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w for w in words if w not in STOPWORDS and len(w) > 1]


def _cosine_similarity(vec_a, vec_b):
    """Compute cosine similarity (0.0 to 1.0) between two sparse TF-IDF dicts."""
    dot_product = sum(weight * vec_b.get(term, 0.0) for term, weight in vec_a.items())
    norm_a = math.sqrt(sum(w * w for w in vec_a.values()))
    norm_b = math.sqrt(sum(w * w for w in vec_b.values()))

    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot_product / (norm_a * norm_b)


def retrieve_top_chunks(question, chunks, top_k=3):
    """
    Find the top_k most relevant chunks using pure-Python TF-IDF + Cosine Similarity.

    Each item in `chunks` must have: chunk_index, page_number, content.
    Returns a list of chunk dicts with an extra "score" field.
    """
    if not chunks:
        return []

    query_tokens = _tokenize(question)

    # For general summary questions, return representative chunks spread across the PDF
    if any(word in query_tokens for word in SUMMARY_WORDS):
        step = max(1, len(chunks) // top_k)
        selected = chunks[::step][:top_k]
        return [{**dict(c), "score": 1.0} for c in selected]

    if not query_tokens:
        return [{**dict(c), "score": 0.0} for c in chunks[:top_k]]

    # 1. Tokenize every chunk
    chunk_token_lists = [_tokenize(c["content"]) for c in chunks]
    total_docs = len(chunks)

    # 2. Document frequency (DF): how many chunks contain each word
    df = Counter()
    for tokens in chunk_token_lists:
        for unique_word in set(tokens):
            df[unique_word] += 1

    # 3. Smoothed IDF: rare words get higher weight than very common words
    idf = {
        term: math.log((1 + total_docs) / (1 + count)) + 1.0
        for term, count in df.items()
    }

    # 4. Build TF-IDF vector for the user's question
    query_counts = Counter(query_tokens)
    query_len = len(query_tokens)
    query_vec = {
        term: (count / query_len) * idf[term]
        for term, count in query_counts.items()
        if term in idf
    }

    if not query_vec:
        # No query words appeared in the document
        return []

    # 5. Score every chunk against the question vector
    scored = []
    for chunk, tokens in zip(chunks, chunk_token_lists):
        if not tokens:
            continue
        counts = Counter(tokens)
        doc_len = len(tokens)
        doc_vec = {
            term: (count / doc_len) * idf[term]
            for term, count in counts.items()
        }
        score = _cosine_similarity(query_vec, doc_vec)
        if score > 0:
            scored.append({**dict(chunk), "score": round(score, 4)})

    # 6. Return the highest-scoring chunks
    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[:top_k]


def build_sources(relevant_chunks, snippet_length=220):
    """Build compact citation objects to show below the AI's answer."""
    sources = []
    for chunk in relevant_chunks:
        text = chunk["content"]
        snippet = text[:snippet_length].rstrip()
        if len(text) > snippet_length:
            snippet += "..."
        sources.append({
            "chunk_index": chunk["chunk_index"],
            "page_number": chunk["page_number"],
            "score": chunk.get("score", 0.0),
            "snippet": snippet,
        })
    return sources


def generate_answer(
    question,
    relevant_chunks,
    api_key,
    model="gemini-3.5-flash-lite",
    chat_history=None,
):
    """
    Send the retrieved chunks, recent chat history, and question to Gemini API.

    Raises RuntimeError with a clear message if the API key is missing or the call fails.
    """
    chat_history = chat_history or []

    if not relevant_chunks and not chat_history:
        return (
            "I could not find relevant information for that question in the uploaded PDF. "
            "Try asking with keywords or topics that appear in the document."
        )

    if not api_key or api_key == "your-gemini-api-key-here":
        raise RuntimeError(
            "GEMINI_API_KEY is missing. Copy .env.example to .env and add your real API key."
        )

    # Combine retrieved chunks into a clearly labeled context block
    if relevant_chunks:
        context_blocks = [
            f"[Page {chunk['page_number']} | Chunk #{chunk['chunk_index'] + 1}]\n{chunk['content']}"
            for chunk in relevant_chunks
        ]
        context_text = "\n\n---\n\n".join(context_blocks)
    else:
        context_text = (
            "(No new PDF excerpts matched directly. If this is a follow-up question, "
            "use the earlier conversation; otherwise state it was not found in the document.)"
        )

    system_prompt = (
        "You are DocuChat, a helpful academic assistant. "
        "Answer the user's question ONLY using the PDF excerpts and prior conversation. "
        "Write in clear, simple English. "
        "Whenever you state a fact from the PDF, mention its page number like (Page 2). "
        "If the excerpts do not contain enough information, clearly say that "
        "the answer was not found in the uploaded document."
    )

    user_prompt = (
        f"PDF EXCERPTS:\n{context_text}\n\n"
        f"USER QUESTION: {question}\n\n"
        f"ANSWER:"
    )

    # Include recent turns so follow-up questions work naturally
    contents = []
    for msg in chat_history:
        gemini_role = "model" if msg["role"] == "assistant" else "user"
        contents.append({"role": gemini_role, "parts": [{"text": msg["content"]}]})
    contents.append({"role": "user", "parts": [{"text": user_prompt}]})

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.2,      # Low temperature = more factual, less guessing
            "maxOutputTokens": 1024,
        },
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=30)
    except requests.RequestException as exc:
        raise RuntimeError(f"Could not reach the Gemini API: {exc}") from exc

    if response.status_code != 200:
        try:
            err_msg = response.json().get("error", {}).get("message", response.text)
        except ValueError:
            err_msg = response.text
        raise RuntimeError(f"Gemini API error ({response.status_code}): {err_msg}")

    data = response.json()
    candidates = data.get("candidates") or []
    if not candidates:
        raise RuntimeError("The AI model returned an empty response. Please try again.")

    parts = candidates[0].get("content", {}).get("parts", [])
    answer_text = "".join(part.get("text", "") for part in parts).strip()

    if not answer_text:
        raise RuntimeError("The AI model returned no text. Please try again.")

    return answer_text


def generate_quiz(chunks, api_key, model="gemini-3.5-flash-lite", num_questions=5):
    """
    Generate interactive multiple-choice questions (MCQs) from the PDF chunks.

    Returns a list of dicts:
    [{ question, options: [4 strings], correct_index, explanation, page_number }]
    """
    if not chunks:
        raise RuntimeError("No text chunks found for this document.")

    if not api_key or api_key == "your-gemini-api-key-here":
        raise RuntimeError(
            "GEMINI_API_KEY is missing. Copy .env.example to .env and add your real API key."
        )

    # Pick up to 5 evenly-spaced chunks across the document for variety
    sample_count = min(len(chunks), 5)
    step = max(1, len(chunks) // sample_count)
    selected = chunks[::step][:sample_count]

    context_text = "\n\n---\n\n".join(
        f"[Page {c['page_number']}]\n{c['content']}" for c in selected
    )

    prompt = (
        f"Based ONLY on the PDF excerpts below, create {num_questions} multiple-choice "
        "questions to help a student revise.\n"
        "Return a valid JSON array of objects. Each object MUST have exactly these keys:\n"
        '- "question": string\n'
        '- "options": array of 4 short answer strings\n'
        '- "correct_index": integer (0, 1, 2, or 3)\n'
        '- "explanation": 1-sentence explanation referencing the concept\n'
        '- "page_number": integer page number from the excerpt\n\n'
        f"PDF EXCERPTS:\n{context_text}"
    )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.3,
            "maxOutputTokens": 1500,
            "responseMimeType": "application/json",
        },
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=35)
    except requests.RequestException as exc:
        raise RuntimeError(f"Could not reach the Gemini API: {exc}") from exc

    if response.status_code != 200:
        try:
            err_msg = response.json().get("error", {}).get("message", response.text)
        except ValueError:
            err_msg = response.text
        raise RuntimeError(f"Gemini API error ({response.status_code}): {err_msg}")

    data = response.json()
    candidates = data.get("candidates") or []
    if not candidates:
        raise RuntimeError("Could not generate quiz. Please try again.")

    raw_text = "".join(
        p.get("text", "") for p in candidates[0].get("content", {}).get("parts", [])
    ).strip()

    try:
        questions = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise RuntimeError("The AI returned an invalid quiz format. Please try again.") from exc

    if not isinstance(questions, list) or not questions:
        raise RuntimeError("No quiz questions could be generated from this PDF.")

    return questions[:num_questions]
