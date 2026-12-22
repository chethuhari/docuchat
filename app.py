"""
app.py - Main Flask server for DocuChat.

Serves HTML pages and JSON REST API endpoints for:
- Uploading PDFs, extracting text, and storing chunks in SQLite
- Asking questions with RAG (TF-IDF retrieval + Google Gemini API)
- Viewing and deleting old documents and chat histories
"""

import json
import os
import uuid

from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.utils import secure_filename

from auth import auth_bp, login_required
from config import Config
from database import get_db, init_app
from rag import (
    build_sources,
    chunk_pages,
    extract_pdf_pages,
    generate_answer,
    generate_quiz,
    retrieve_top_chunks,
)


def allowed_file(filename):
    """Return True if filename has an allowed extension (.pdf)."""
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in Config.ALLOWED_EXTENSIONS
    )


def create_app():
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_object(Config)

    # Ensure uploads/ and instance/ folders exist
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(os.path.dirname(app.config["DATABASE_PATH"]), exist_ok=True)

    # Set up SQLite database & register login/signup blueprint
    init_app(app)
    app.register_blueprint(auth_bp)

    # Friendly error when an uploaded file exceeds MAX_CONTENT_LENGTH (16 MB)
    @app.errorhandler(413)
    def file_too_large(error):
        return jsonify({"error": "File is too large. Maximum allowed size is 16 MB."}), 413

    # --------------------------------------------------------
    # PAGE ROUTES (HTML)
    # --------------------------------------------------------

    @app.route("/")
    def index():
        if "user_id" in session:
            return redirect(url_for("dashboard"))
        return redirect(url_for("auth.login"))

    @app.route("/dashboard")
    @login_required
    def dashboard():
        return render_template("dashboard.html", user_name=session.get("user_name"))

    @app.route("/chat/<int:chat_id>")
    @login_required
    def chat_page(chat_id):
        db = get_db()
        user_id = session["user_id"]

        # Make sure this chat exists AND belongs to the logged-in user
        chat = db.execute(
            """
            SELECT c.id, c.title, c.document_id, c.created_at,
                   d.original_filename, d.page_count, d.chunk_count
            FROM chats c
            JOIN documents d ON c.document_id = d.id
            WHERE c.id = ? AND c.user_id = ?
            """,
            (chat_id, user_id),
        ).fetchone()

        if chat is None:
            flash("Chat not found or you do not have access to it.", "error")
            return redirect(url_for("dashboard"))

        # Fetch all chats for the sidebar list
        all_chats = db.execute(
            """
            SELECT c.id, c.title, d.original_filename
            FROM chats c
            JOIN documents d ON c.document_id = d.id
            WHERE c.user_id = ?
            ORDER BY c.created_at DESC, c.id DESC
            """,
            (user_id,),
        ).fetchall()

        return render_template(
            "chat.html",
            user_name=session.get("user_name"),
            chat=chat,
            all_chats=all_chats,
        )

    # --------------------------------------------------------
    # API ROUTES: DOCUMENTS
    # --------------------------------------------------------

    @app.route("/api/documents/upload", methods=["POST"])
    @login_required
    def upload_document():
        if "file" not in request.files:
            return jsonify({"error": "No PDF file was sent."}), 400

        file = request.files["file"]
        if not file or file.filename == "":
            return jsonify({"error": "Please select a PDF file to upload."}), 400

        if not allowed_file(file.filename):
            return jsonify({"error": "Only PDF (.pdf) files are allowed."}), 400

        original_name = secure_filename(file.filename) or "document.pdf"
        # Save under a unique UUID name to avoid overwriting another user's file
        stored_name = f"{uuid.uuid4().hex}.pdf"
        pdf_path = os.path.join(app.config["UPLOAD_FOLDER"], stored_name)
        file.save(pdf_path)

        try:
            # Step A: Extract text page by page
            total_pages, pages = extract_pdf_pages(pdf_path)

            # Step B: Split page text into overlapping chunks
            chunks = chunk_pages(
                pages,
                chunk_size=app.config["CHUNK_SIZE"],
                chunk_overlap=app.config["CHUNK_OVERLAP"],
            )

            # Step C: Save document, chunks, and initial chat session in SQLite
            db = get_db()
            user_id = session["user_id"]

            doc_cursor = db.execute(
                """
                INSERT INTO documents
                    (user_id, original_filename, stored_filename, page_count, chunk_count)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, original_name, stored_name, total_pages, len(chunks)),
            )
            doc_id = doc_cursor.lastrowid

            db.executemany(
                """
                INSERT INTO chunks (document_id, chunk_index, page_number, content)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (doc_id, c["chunk_index"], c["page_number"], c["content"])
                    for c in chunks
                ],
            )

            chat_cursor = db.execute(
                "INSERT INTO chats (user_id, document_id, title) VALUES (?, ?, ?)",
                (user_id, doc_id, f"Chat: {original_name}"),
            )
            chat_id = chat_cursor.lastrowid

            db.commit()

        except ValueError as exc:
            # Remove bad PDF file from disk (e.g., scanned/empty PDF)
            if os.path.exists(pdf_path):
                os.remove(pdf_path)
            return jsonify({"error": str(exc)}), 400
        except Exception as exc:
            if os.path.exists(pdf_path):
                os.remove(pdf_path)
            return jsonify({"error": f"Failed to process PDF: {exc}"}), 500

        return jsonify({
            "message": "PDF uploaded and processed successfully.",
            "document": {
                "id": doc_id,
                "original_filename": original_name,
                "page_count": total_pages,
                "chunk_count": len(chunks),
            },
            "chat_id": chat_id,
        }), 201

    @app.route("/api/documents", methods=["GET"])
    @login_required
    def list_documents():
        db = get_db()
        rows = db.execute(
            """
            SELECT d.id, d.original_filename, d.page_count, d.chunk_count,
                   d.created_at, COUNT(c.id) AS chat_count
            FROM documents d
            LEFT JOIN chats c ON c.document_id = d.id
            WHERE d.user_id = ?
            GROUP BY d.id
            ORDER BY d.created_at DESC, d.id DESC
            """,
            (session["user_id"],),
        ).fetchall()

        return jsonify({"documents": [dict(row) for row in rows]})

    @app.route("/api/documents/<int:doc_id>", methods=["DELETE"])
    @login_required
    def delete_document(doc_id):
        db = get_db()
        doc = db.execute(
            "SELECT id, stored_filename FROM documents WHERE id = ? AND user_id = ?",
            (doc_id, session["user_id"]),
        ).fetchone()

        if doc is None:
            return jsonify({"error": "Document not found."}), 404

        # ON DELETE CASCADE removes chunks, chats, and messages automatically
        db.execute("DELETE FROM documents WHERE id = ? AND user_id = ?", (doc_id, session["user_id"]))
        db.commit()

        # Also remove the physical PDF file from uploads/
        pdf_path = os.path.join(app.config["UPLOAD_FOLDER"], doc["stored_filename"])
        if os.path.exists(pdf_path):
            os.remove(pdf_path)

        return jsonify({"message": "Document and related chats deleted."})

    # --------------------------------------------------------
    # API ROUTES: CHATS & MESSAGES (RAG)
    # --------------------------------------------------------

    @app.route("/api/chats", methods=["POST"])
    @login_required
    def create_chat():
        data = request.get_json(silent=True) or {}
        doc_id = data.get("document_id")
        if not doc_id:
            return jsonify({"error": "document_id is required."}), 400

        db = get_db()
        user_id = session["user_id"]

        # Verify the document belongs to this user
        doc = db.execute(
            "SELECT id, original_filename FROM documents WHERE id = ? AND user_id = ?",
            (doc_id, user_id),
        ).fetchone()
        if doc is None:
            return jsonify({"error": "Document not found."}), 404

        title = (data.get("title") or f"Chat: {doc['original_filename']}").strip()[:100]
        cursor = db.execute(
            "INSERT INTO chats (user_id, document_id, title) VALUES (?, ?, ?)",
            (user_id, doc_id, title),
        )
        db.commit()

        return jsonify({
            "chat": {
                "id": cursor.lastrowid,
                "document_id": doc_id,
                "title": title,
                "original_filename": doc["original_filename"],
            }
        }), 201

    @app.route("/api/chats", methods=["GET"])
    @login_required
    def list_chats():
        db = get_db()
        user_id = session["user_id"]
        doc_id = request.args.get("doc_id", type=int)

        if doc_id is not None:
            rows = db.execute(
                """
                SELECT c.id, c.title, c.document_id, c.created_at,
                       d.original_filename, COUNT(m.id) AS message_count
                FROM chats c
                JOIN documents d ON c.document_id = d.id
                LEFT JOIN messages m ON m.chat_id = c.id
                WHERE c.user_id = ? AND c.document_id = ?
                GROUP BY c.id
                ORDER BY c.created_at DESC, c.id DESC
                """,
                (user_id, doc_id),
            ).fetchall()
        else:
            rows = db.execute(
                """
                SELECT c.id, c.title, c.document_id, c.created_at,
                       d.original_filename, COUNT(m.id) AS message_count
                FROM chats c
                JOIN documents d ON c.document_id = d.id
                LEFT JOIN messages m ON m.chat_id = c.id
                WHERE c.user_id = ?
                GROUP BY c.id
                ORDER BY c.created_at DESC, c.id DESC
                """,
                (user_id,),
            ).fetchall()

        return jsonify({"chats": [dict(row) for row in rows]})

    @app.route("/api/chats/<int:chat_id>/messages", methods=["GET"])
    @login_required
    def get_messages(chat_id):
        db = get_db()
        chat = db.execute(
            "SELECT id FROM chats WHERE id = ? AND user_id = ?",
            (chat_id, session["user_id"]),
        ).fetchone()
        if chat is None:
            return jsonify({"error": "Chat not found."}), 404

        rows = db.execute(
            """
            SELECT id, role, content, sources_json, created_at
            FROM messages
            WHERE chat_id = ?
            ORDER BY id ASC
            """,
            (chat_id,),
        ).fetchall()

        messages = []
        for row in rows:
            sources = json.loads(row["sources_json"]) if row["sources_json"] else []
            messages.append({
                "id": row["id"],
                "role": row["role"],
                "content": row["content"],
                "sources": sources,
                "created_at": row["created_at"],
            })

        return jsonify({"messages": messages})

    @app.route("/api/chats/<int:chat_id>/ask", methods=["POST"])
    @login_required
    def ask_question(chat_id):
        data = request.get_json(silent=True) or {}
        question = (data.get("question") or "").strip()

        if not question:
            return jsonify({"error": "Please enter a question."}), 400
        if len(question) > 2000:
            return jsonify({"error": "Question is too long (max 2000 characters)."}), 400

        db = get_db()
        user_id = session["user_id"]

        chat = db.execute(
            "SELECT id, document_id, title FROM chats WHERE id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        if chat is None:
            return jsonify({"error": "Chat not found."}), 404

        # 1. Load all saved chunks for this chat's document
        chunk_rows = db.execute(
            """
            SELECT chunk_index, page_number, content
            FROM chunks
            WHERE document_id = ?
            ORDER BY chunk_index ASC
            """,
            (chat["document_id"],),
        ).fetchall()
        chunks = [dict(row) for row in chunk_rows]

        # 2. Retrieve the top relevant chunks using TF-IDF
        relevant_chunks = retrieve_top_chunks(
            question, chunks, top_k=app.config["TOP_K_CHUNKS"]
        )
        sources = build_sources(relevant_chunks)

        # 3. Load recent chat messages for follow-up question context
        history_rows = db.execute(
            """
            SELECT role, content
            FROM messages
            WHERE chat_id = ?
            ORDER BY id DESC
            LIMIT 6
            """,
            (chat_id,),
        ).fetchall()
        chat_history = [dict(row) for row in reversed(history_rows)]

        # 4. Call Gemini API to generate a grounded answer
        try:
            answer = generate_answer(
                question=question,
                relevant_chunks=relevant_chunks,
                api_key=app.config["GEMINI_API_KEY"],
                model=app.config["GEMINI_MODEL"],
                chat_history=chat_history,
            )
        except RuntimeError as exc:
            return jsonify({"error": str(exc)}), 502

        # 5. Save both user question and AI answer in SQLite
        db.execute(
            "INSERT INTO messages (chat_id, role, content, sources_json) VALUES (?, ?, ?, ?)",
            (chat_id, "user", question, None),
        )
        db.execute(
            "INSERT INTO messages (chat_id, role, content, sources_json) VALUES (?, ?, ?, ?)",
            (chat_id, "assistant", answer, json.dumps(sources)),
        )

        # Give the chat a helpful short title from the first question
        if chat["title"].startswith("Chat: ") or chat["title"] == "New Chat":
            new_title = question[:55] + ("..." if len(question) > 55 else "")
            db.execute("UPDATE chats SET title = ? WHERE id = ?", (new_title, chat_id))

        db.commit()

        return jsonify({
            "question": question,
            "answer": answer,
            "sources": sources,
        })

    @app.route("/api/chats/<int:chat_id>/quiz", methods=["POST"])
    @login_required
    def create_quiz(chat_id):
        db = get_db()
        chat = db.execute(
            "SELECT id, document_id FROM chats WHERE id = ? AND user_id = ?",
            (chat_id, session["user_id"]),
        ).fetchone()
        if chat is None:
            return jsonify({"error": "Chat not found."}), 404

        chunk_rows = db.execute(
            """
            SELECT chunk_index, page_number, content
            FROM chunks
            WHERE document_id = ?
            ORDER BY chunk_index ASC
            """,
            (chat["document_id"],),
        ).fetchall()
        chunks = [dict(row) for row in chunk_rows]

        try:
            questions = generate_quiz(
                chunks=chunks,
                api_key=app.config["GEMINI_API_KEY"],
                model=app.config["GEMINI_MODEL"],
            )
        except RuntimeError as exc:
            return jsonify({"error": str(exc)}), 502

        return jsonify({"questions": questions})

    @app.route("/api/chats/<int:chat_id>", methods=["DELETE"])
    @login_required
    def delete_chat(chat_id):
        db = get_db()
        cursor = db.execute(
            "DELETE FROM chats WHERE id = ? AND user_id = ?",
            (chat_id, session["user_id"]),
        )
        db.commit()

        if cursor.rowcount == 0:
            return jsonify({"error": "Chat not found."}), 404

        return jsonify({"message": "Chat deleted."})

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
