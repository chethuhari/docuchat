/**
 * dashboard.js - Handles PDF upload, listing, creating chats,
 * and deleting old documents/chats on the Dashboard page.
 *
 * Uses textContent instead of innerHTML for user data to prevent XSS attacks.
 */

const uploadForm = document.getElementById("upload-form");
const fileInput = document.getElementById("pdf-file");
const fileDrop = document.querySelector(".file-drop");
const fileLabel = document.getElementById("file-label");
const uploadBtn = document.getElementById("upload-btn");
const statusBanner = document.getElementById("status-banner");
const documentsList = document.getElementById("documents-list");
const chatsList = document.getElementById("chats-list");
const docCountBadge = document.getElementById("doc-count-badge");
const chatCountBadge = document.getElementById("chat-count-badge");

function updateSelectedFileLabel() {
  const file = fileInput.files[0];
  if (file) {
    const sizeMb = (file.size / (1024 * 1024)).toFixed(2);
    fileLabel.textContent = `Selected: ${file.name} (${sizeMb} MB)`;
  } else {
    fileLabel.textContent = "Drag & drop a PDF here, or click to choose (syllabus, notes)";
  }
}

// Drag-and-drop PDF support
if (fileDrop) {
  ["dragenter", "dragover"].forEach((evtName) => {
    fileDrop.addEventListener(evtName, (e) => {
      e.preventDefault();
      fileDrop.classList.add("drag-over");
    });
  });

  ["dragleave", "drop"].forEach((evtName) => {
    fileDrop.addEventListener(evtName, (e) => {
      e.preventDefault();
      fileDrop.classList.remove("drag-over");
    });
  });

  fileDrop.addEventListener("drop", (e) => {
    const droppedFiles = e.dataTransfer?.files;
    if (!droppedFiles || droppedFiles.length === 0) return;
    const file = droppedFiles[0];
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      showStatus("Please drop a valid .pdf file.", "error");
      return;
    }
    const dt = new DataTransfer();
    dt.items.add(file);
    fileInput.files = dt.files;
    updateSelectedFileLabel();
  });
}

function showStatus(message, type = "success") {
  statusBanner.textContent = message;
  statusBanner.className = `status-banner status-${type}`;
}

function hideStatus() {
  statusBanner.className = "status-banner hidden";
  statusBanner.textContent = "";
}

function formatDate(dateString) {
  if (!dateString) return "";
  // SQLite CURRENT_TIMESTAMP is UTC ("YYYY-MM-DD HH:MM:SS")
  const parsed = new Date(dateString.replace(" ", "T") + "Z");
  if (Number.isNaN(parsed.getTime())) return dateString;
  return parsed.toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

// Show selected filename nicely inside the upload box
fileInput.addEventListener("change", () => {
  const file = fileInput.files[0];
  if (file) {
    const sizeMb = (file.size / (1024 * 1024)).toFixed(2);
    fileLabel.textContent = `Selected: ${file.name} (${sizeMb} MB)`;
  } else {
    fileLabel.textContent = "Choose a PDF file (e.g., college syllabus, notes, handbook)";
  }
});

// Handle PDF upload
uploadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  hideStatus();

  const file = fileInput.files[0];
  if (!file) {
    showStatus("Please select a PDF file first.", "error");
    return;
  }

  const formData = new FormData();
  formData.append("file", file);

  uploadBtn.disabled = true;
  uploadBtn.textContent = "Processing PDF...";

  try {
    const response = await fetch("/api/documents/upload", {
      method: "POST",
      body: formData,
    });
    const data = await response.json();

    if (!response.ok) {
      showStatus(data.error || "Upload failed. Please try again.", "error");
      return;
    }

    showStatus(
      `Uploaded "${data.document.original_filename}" (${data.document.page_count} pages, ${data.document.chunk_count} chunks). Opening chat...`,
      "success"
    );
    uploadForm.reset();
    fileLabel.textContent = "Choose a PDF file (e.g., college syllabus, notes, handbook)";

    await Promise.all([loadDocuments(), loadChats()]);

    // Open the newly created chat session automatically
    setTimeout(() => {
      window.location.href = `/chat/${data.chat_id}`;
    }, 900);
  } catch (err) {
    showStatus("Network error while uploading PDF. Is the server running?", "error");
  } finally {
    uploadBtn.disabled = false;
    uploadBtn.textContent = "Upload & Process";
  }
});

async function loadDocuments() {
  try {
    const response = await fetch("/api/documents");
    const data = await response.json();

    if (!response.ok) {
      documentsList.textContent = "";
      const err = document.createElement("p");
      err.className = "empty-state";
      err.textContent = data.error || "Could not load documents.";
      documentsList.appendChild(err);
      return;
    }

    const docs = data.documents || [];
    docCountBadge.textContent = String(docs.length);
    documentsList.textContent = "";

    if (docs.length === 0) {
      const empty = document.createElement("p");
      empty.className = "empty-state";
      empty.textContent = "No PDFs uploaded yet. Upload your first document above!";
      documentsList.appendChild(empty);
      return;
    }

    docs.forEach((doc) => {
      const row = document.createElement("div");
      row.className = "list-item";

      const info = document.createElement("div");
      info.className = "item-info";

      const title = document.createElement("div");
      title.className = "item-title";
      title.textContent = doc.original_filename;

      const meta = document.createElement("div");
      meta.className = "item-meta";
      meta.textContent = `${doc.page_count} page(s) • ${doc.chunk_count} chunk(s) • ${formatDate(doc.created_at)}`;

      info.appendChild(title);
      info.appendChild(meta);

      const actions = document.createElement("div");
      actions.className = "item-actions";

      const newChatBtn = document.createElement("button");
      newChatBtn.type = "button";
      newChatBtn.className = "btn btn-primary btn-sm";
      newChatBtn.textContent = "New Chat";
      newChatBtn.addEventListener("click", () => startNewChat(doc.id));

      const deleteBtn = document.createElement("button");
      deleteBtn.type = "button";
      deleteBtn.className = "btn btn-danger btn-sm";
      deleteBtn.textContent = "Delete";
      deleteBtn.addEventListener("click", () => deleteDocument(doc.id, doc.original_filename));

      actions.appendChild(newChatBtn);
      actions.appendChild(deleteBtn);

      row.appendChild(info);
      row.appendChild(actions);
      documentsList.appendChild(row);
    });
  } catch (err) {
    showStatus("Failed to load documents.", "error");
  }
}

async function loadChats() {
  try {
    const response = await fetch("/api/chats");
    const data = await response.json();

    if (!response.ok) {
      chatsList.textContent = "";
      const err = document.createElement("p");
      err.className = "empty-state";
      err.textContent = data.error || "Could not load chats.";
      chatsList.appendChild(err);
      return;
    }

    const chats = data.chats || [];
    chatCountBadge.textContent = String(chats.length);
    chatsList.textContent = "";

    if (chats.length === 0) {
      const empty = document.createElement("p");
      empty.className = "empty-state";
      empty.textContent = "No chats yet. Upload a PDF to start chatting!";
      chatsList.appendChild(empty);
      return;
    }

    chats.forEach((chat) => {
      const row = document.createElement("div");
      row.className = "list-item";

      const info = document.createElement("div");
      info.className = "item-info";

      const title = document.createElement("div");
      title.className = "item-title";
      title.textContent = chat.title;

      const meta = document.createElement("div");
      meta.className = "item-meta";
      meta.textContent = `${chat.original_filename} • ${chat.message_count} message(s) • ${formatDate(chat.created_at)}`;

      info.appendChild(title);
      info.appendChild(meta);

      const actions = document.createElement("div");
      actions.className = "item-actions";

      const openLink = document.createElement("a");
      openLink.href = `/chat/${chat.id}`;
      openLink.className = "btn btn-outline btn-sm";
      openLink.textContent = "Open";

      const deleteBtn = document.createElement("button");
      deleteBtn.type = "button";
      deleteBtn.className = "btn btn-danger btn-sm";
      deleteBtn.textContent = "Delete";
      deleteBtn.addEventListener("click", () => deleteChat(chat.id, chat.title));

      actions.appendChild(openLink);
      actions.appendChild(deleteBtn);

      row.appendChild(info);
      row.appendChild(actions);
      chatsList.appendChild(row);
    });
  } catch (err) {
    showStatus("Failed to load chats.", "error");
  }
}

async function startNewChat(docId) {
  try {
    const response = await fetch("/api/chats", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ document_id: docId }),
    });
    const data = await response.json();
    if (!response.ok) {
      showStatus(data.error || "Could not create chat.", "error");
      return;
    }
    window.location.href = `/chat/${data.chat.id}`;
  } catch (err) {
    showStatus("Network error while starting a new chat.", "error");
  }
}

async function deleteDocument(docId, filename) {
  const ok = window.confirm(
    `Delete "${filename}"?\nThis will also delete all of its chunks and chat history.`
  );
  if (!ok) return;

  try {
    const response = await fetch(`/api/documents/${docId}`, { method: "DELETE" });
    const data = await response.json();
    if (!response.ok) {
      showStatus(data.error || "Could not delete document.", "error");
      return;
    }
    showStatus(`Deleted "${filename}" and its chats.`, "success");
    await Promise.all([loadDocuments(), loadChats()]);
  } catch (err) {
    showStatus("Network error while deleting document.", "error");
  }
}

async function deleteChat(chatId, title) {
  const ok = window.confirm(`Delete chat "${title}" and all its messages?`);
  if (!ok) return;

  try {
    const response = await fetch(`/api/chats/${chatId}`, { method: "DELETE" });
    const data = await response.json();
    if (!response.ok) {
      showStatus(data.error || "Could not delete chat.", "error");
      return;
    }
    showStatus("Chat deleted.", "success");
    await loadChats();
  } catch (err) {
    showStatus("Network error while deleting chat.", "error");
  }
}

// Initial load when Dashboard opens
loadDocuments();
loadChats();
