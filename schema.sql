-- ============================================================
-- DocuChat Database Schema (SQLite)
-- Tables: users, documents, chunks, chats, messages
-- ============================================================

-- Always enable foreign keys in SQLite so ON DELETE CASCADE works
PRAGMA foreign_keys = ON;

-- 1. USERS: stores registered accounts with hashed passwords
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name     TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 2. DOCUMENTS: stores metadata for each PDF uploaded by a user
CREATE TABLE IF NOT EXISTS documents (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id           INTEGER NOT NULL,
    original_filename TEXT NOT NULL,
    stored_filename   TEXT NOT NULL UNIQUE,
    page_count        INTEGER NOT NULL DEFAULT 0,
    chunk_count       INTEGER NOT NULL DEFAULT 0,
    created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- 3. CHUNKS: stores small text pieces extracted from each PDF page
CREATE TABLE IF NOT EXISTS chunks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL,
    chunk_index INTEGER NOT NULL,
    page_number INTEGER NOT NULL,
    content     TEXT NOT NULL,
    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
);

-- 4. CHATS: stores chat sessions (linked to one user and one document)
CREATE TABLE IF NOT EXISTS chats (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    document_id INTEGER NOT NULL,
    title       TEXT NOT NULL DEFAULT 'New Chat',
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
);

-- 5. MESSAGES: stores every user question and AI answer inside a chat
CREATE TABLE IF NOT EXISTS messages (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id      INTEGER NOT NULL,
    role         TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content      TEXT NOT NULL,
    sources_json TEXT, -- JSON list of source chunks/pages for assistant replies
    created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (chat_id) REFERENCES chats(id) ON DELETE CASCADE
);

-- Indexes make lookups by foreign keys much faster
CREATE INDEX IF NOT EXISTS idx_documents_user_id   ON documents(user_id);
CREATE INDEX IF NOT EXISTS idx_chunks_document_id  ON chunks(document_id);
CREATE INDEX IF NOT EXISTS idx_chats_user_id       ON chats(user_id);
CREATE INDEX IF NOT EXISTS idx_chats_document_id   ON chats(document_id);
CREATE INDEX IF NOT EXISTS idx_messages_chat_id    ON messages(chat_id);


-- ============================================================
-- SAMPLE SQL QUERIES (For testing in DB Browser / viva demos)
-- Uncomment any query below to run it manually.
-- ============================================================

-- 1) Get all documents uploaded by user #1 (newest first)
-- SELECT id, original_filename, page_count, chunk_count, created_at
-- FROM documents
-- WHERE user_id = 1
-- ORDER BY created_at DESC;

-- 2) Get all text chunks for document #1 in reading order
-- SELECT chunk_index, page_number, content
-- FROM chunks
-- WHERE document_id = 1
-- ORDER BY chunk_index ASC;

-- 3) Get all chats for user #1 along with document name and message count
-- SELECT c.id, c.title, d.original_filename, COUNT(m.id) AS message_count, c.created_at
-- FROM chats c
-- JOIN documents d ON c.document_id = d.id
-- LEFT JOIN messages m ON m.chat_id = c.id
-- WHERE c.user_id = 1
-- GROUP BY c.id
-- ORDER BY c.created_at DESC;

-- 4) Get complete message history for chat #1
-- SELECT role, content, sources_json, created_at
-- FROM messages
-- WHERE chat_id = 1
-- ORDER BY id ASC;

-- 5) Delete document #1 (automatically deletes its chunks, chats, and messages)
-- DELETE FROM documents
-- WHERE id = 1 AND user_id = 1;
