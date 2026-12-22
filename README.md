<p align="center">
  <img src="static/images/logo.svg" alt="DocuChat Logo" width="76" />
</p>

# DocuChat: RAG Document Question-Answering Chatbot

A full-stack web application that lets users upload PDF documents (such as college syllabi, notes, or handbooks) and ask natural-language questions grounded directly in those documents — complete with **page-number source citations** and persistent chat history.

Built as a final-year B.Tech CSE project using clean, beginner-friendly code without heavy frontend frameworks or ORMs.

---

## Features

- **User Authentication:** Sign up, log in, and log out with salted password hashing (`werkzeug.security`).
- **PDF Processing:** Extracts text page by page (`pypdf`), splits it into overlapping chunks (~800 chars, 150-char overlap), and stores chunks with exact page numbers in SQLite.
- **RAG Pipeline:** Retrieves the top 3 relevant chunks using pure-Python **TF-IDF + Cosine Similarity** and sends them with the question to the **Google Gemini API**.
- **Source Citations:** Every AI reply includes expandable source cards showing the **page number**, **chunk number**, **match score**, and text snippet.
- **Persistent History:** Saves chats and messages per user and per document.
- **Document & Chat Management:** Dashboard to upload PDFs, start multiple chats per document, and delete old documents/chats (with SQLite `ON DELETE CASCADE`).
- **Responsive UI:** Clean HTML, CSS, and vanilla JavaScript interface that works on desktop and mobile.
- **Security Basics:** `.env` secret management, parameterized SQL queries (prevents SQL Injection), `textContent` DOM rendering (prevents XSS), UUID upload filenames, and strict per-user ownership checks.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| Frontend | HTML5, CSS3, Vanilla JavaScript (`fetch` API) |
| Backend | Python 3, Flask, Flask Blueprints |
| Database | SQLite 3 (normalized SQL schema, `PRAGMA foreign_keys = ON`) |
| AI / RAG | `pypdf`, pure-Python TF-IDF + Cosine Similarity, Google Gemini REST API |

---

## Architecture

```text
Browser (HTML / CSS / JS)
        │  HTTP / JSON (fetch)
        ▼
Flask Server (app.py, auth.py, config.py)
   ├── database.py  ──► SQLite (instance/docuchat.db)
   │                    Tables: users, documents, chunks, chats, messages
   └── rag.py       ──► PDF extraction ─► Chunking ─► TF-IDF retrieval
                                                           │
                                                           ▼
                                               Google Gemini API (.env key)
                                                           │
                                                           ▼
                                          Grounded Answer + Page Citations
```

---

## Project Structure

```text
docuchat/
├── app.py                  # Main Flask server (page routes & REST API)
├── auth.py                 # Authentication Blueprint (signup, login, logout)
├── config.py               # Loads settings & secrets from .env
├── database.py             # SQLite connection & initialization helpers
├── rag.py                  # PDF extraction, chunking, TF-IDF & Gemini API call
├── schema.sql              # SQL schema (5 tables + indexes + sample queries)
├── requirements.txt        # Python dependencies (includes gunicorn for deployment)
├── render.yaml             # Render.com deployment blueprint
├── .env.example            # Environment variable template
├── .gitignore              # Excludes .env, venv/, instance/, uploads/
├── templates/              # Jinja2 HTML pages
│   ├── base.html
│   ├── login.html
│   ├── signup.html
│   ├── dashboard.html
│   └── chat.html
└── static/
    ├── css/
    │   └── style.css
    ├── images/
    │   └── logo.svg
    └── js/
        ├── dashboard.js
        └── chat.js
```

---

## Database Schema

5 tables linked with primary keys and foreign keys (`ON DELETE CASCADE`):

- **`users`**: `id`, `full_name`, `email` (`UNIQUE`), `password_hash`, `created_at`
- **`documents`**: `id`, `user_id` (FK), `original_filename`, `stored_filename` (`UNIQUE`), `page_count`, `chunk_count`, `created_at`
- **`chunks`**: `id`, `document_id` (FK), `chunk_index`, `page_number`, `content`
- **`chats`**: `id`, `user_id` (FK), `document_id` (FK), `title`, `created_at`
- **`messages`**: `id`, `chat_id` (FK), `role` (`user`/`assistant`), `content`, `sources_json`, `created_at`

See [schema.sql](schema.sql) for full DDL and sample SQL queries.

---

## How to Run Locally

### 1. Clone the repository
```bash
git clone https://github.com/chethuhari/docuchat.git
cd docuchat
```

### 2. Create & activate a virtual environment

**Windows (Command Prompt):**
```bat
python -m venv venv
venv\Scripts\activate
```

**Windows (PowerShell):**
```powershell
python -m venv venv
venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure `.env`
Copy `.env.example` to `.env`:
```bash
# Windows CMD:
copy .env.example .env

# macOS / Linux / PowerShell:
cp .env.example .env
```

Generate a random `SECRET_KEY`:
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Add your keys to `.env`:
```env
SECRET_KEY=your-generated-random-string
GEMINI_API_KEY=your-gemini-api-key-from-google-ai-studio
GEMINI_MODEL=gemini-3.5-flash-lite
```
Get a free Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey).

### 5. Run the app
```bash
python app.py
```
Open **`http://127.0.0.1:5000`** in your browser. The SQLite database (`instance/docuchat.db`) and `uploads/` folder are created automatically on first run.

---

## API Endpoints

### Page Routes
| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/` | Redirects to `/dashboard` or `/login` |
| `GET, POST` | `/signup` | Register a new user account |
| `GET, POST` | `/login` | Authenticate user and start session |
| `GET` | `/logout` | Clear session and log out |
| `GET` | `/dashboard` | Upload PDFs, view/delete documents & chats |
| `GET` | `/chat/<chat_id>` | Open chat interface for a saved session |

### REST API Routes (JSON)
| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `POST` | `/api/documents/upload` | Upload PDF, extract text, chunk & store in SQLite |
| `GET` | `/api/documents` | List logged-in user's documents |
| `DELETE` | `/api/documents/<doc_id>` | Delete document, PDF file, chunks & linked chats |
| `POST` | `/api/chats` | Start a new chat for an existing document |
| `GET` | `/api/chats` | List user's chats (optional `?doc_id=<id>`) |
| `GET` | `/api/chats/<chat_id>/messages` | Fetch message history with citations |
| `POST` | `/api/chats/<chat_id>/ask` | Run RAG pipeline and return answer + sources |
| `DELETE` | `/api/chats/<chat_id>` | Delete a chat and its messages |

---

## Deploy on Render (Live URL)

1. Push this repository to GitHub (includes `gunicorn` in `requirements.txt` and `render.yaml`).
2. Sign in to [Render](https://render.com) with GitHub → **New +** → **Blueprint** (or **Web Service**) → select **`chethuhari/docuchat`**.
3. Add your `GEMINI_API_KEY` under **Environment Variables** (`SECRET_KEY` is auto-generated).
4. Click **Deploy** — Render builds the app and gives you a live `https://...onrender.com` link.

> **Note:** Render's free tier uses temporary disk storage, so SQLite data and uploaded PDFs reset on redeploy/restart. For permanent production storage, upgrade to PostgreSQL + cloud object storage (or host on a persistent disk / PythonAnywhere).

---

## Limitations & Future Improvements

- **Semantic Search:** Upgrade retrieval from TF-IDF to vector embeddings (e.g., `pgvector` or FAISS) for better synonym/meaning-based matching.
- **OCR Support:** Add OCR (e.g., Tesseract) to support scanned image-only PDFs.
- **Streaming Responses:** Stream AI tokens live into the chat window for faster perceived speed.
- **Production Deployment:** Migrate from SQLite to PostgreSQL and serve with Gunicorn.
