/**
 * chat.js - Loads chat history, sends questions to the RAG API,
 * and renders answers with expandable source chunk citations.
 *
 * Uses textContent instead of innerHTML for safety against XSS attacks.
 */

const chatLayout = document.querySelector(".chat-layout");
const chatId = chatLayout.dataset.chatId;

const messagesContainer = document.getElementById("messages-container");
const askForm = document.getElementById("ask-form");
const questionInput = document.getElementById("question-input");
const sendBtn = document.getElementById("send-btn");
const chatError = document.getElementById("chat-error");
const chatTitleText = document.getElementById("chat-title-text");
const sidebar = document.getElementById("chat-sidebar");
const sidebarToggle = document.getElementById("sidebar-toggle");
const quizBtn = document.getElementById("quiz-btn");
const exportBtn = document.getElementById("export-btn");

const SUGGESTED_QUESTIONS = [
  "Give me a summary of this document",
  "What are the main topics covered?",
  "List any important units, dates, or requirements",
];

function showError(message) {
  chatError.textContent = message;
  chatError.classList.remove("hidden");
}

function hideError() {
  chatError.textContent = "";
  chatError.classList.add("hidden");
}

function scrollToBottom() {
  messagesContainer.scrollTop = messagesContainer.scrollHeight;
}

// Toggle sidebar drawer on small/mobile screens
if (sidebarToggle) {
  sidebarToggle.addEventListener("click", () => {
    sidebar.classList.toggle("open");
  });
}

function renderWelcomeState() {
  messagesContainer.textContent = "";

  const box = document.createElement("div");
  box.className = "welcome-box";

  const heading = document.createElement("h2");
  heading.textContent = "Ask anything about your PDF";

  const desc = document.createElement("p");
  desc.textContent =
    "DocuChat finds the most relevant chunks from your document and shows the exact page citations below every answer.";

  const chips = document.createElement("div");
  chips.className = "chip-list";

  SUGGESTED_QUESTIONS.forEach((text) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "chip-btn";
    btn.textContent = text;
    btn.addEventListener("click", () => {
      questionInput.value = text;
      sendQuestion(text);
    });
    chips.appendChild(btn);
  });

  box.appendChild(heading);
  box.appendChild(desc);
  box.appendChild(chips);
  messagesContainer.appendChild(box);
}

/**
 * Safely format inline **bold** and `code` using DOM nodes (no innerHTML).
 */
function appendInlineMarkdown(parent, text) {
  const tokenRegex = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let lastIndex = 0;
  let match;

  while ((match = tokenRegex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parent.appendChild(document.createTextNode(text.slice(lastIndex, match.index)));
    }
    const token = match[0];
    if (token.startsWith("**") && token.endsWith("**")) {
      const strong = document.createElement("strong");
      strong.textContent = token.slice(2, -2);
      parent.appendChild(strong);
    } else if (token.startsWith("`") && token.endsWith("`")) {
      const code = document.createElement("code");
      code.textContent = token.slice(1, -1);
      parent.appendChild(code);
    }
    lastIndex = tokenRegex.lastIndex;
  }

  if (lastIndex < text.length) {
    parent.appendChild(document.createTextNode(text.slice(lastIndex)));
  }
}

/**
 * Safely render simple Markdown (headings, lists, code blocks, paragraphs)
 * into a container without using innerHTML (100% XSS-safe).
 */
function renderFormattedMarkdown(container, markdownText) {
  const lines = String(markdownText || "").split(/\r?\n/);
  let currentList = null;
  let inCodeBlock = false;
  let codeLines = [];

  function closeList() {
    if (currentList) {
      container.appendChild(currentList);
      currentList = null;
    }
  }

  lines.forEach((rawLine) => {
    const trimmed = rawLine.trim();

    if (trimmed.startsWith("```")) {
      closeList();
      if (!inCodeBlock) {
        inCodeBlock = true;
        codeLines = [];
      } else {
        const pre = document.createElement("pre");
        const code = document.createElement("code");
        code.textContent = codeLines.join("\n");
        pre.appendChild(code);
        container.appendChild(pre);
        inCodeBlock = false;
        codeLines = [];
      }
      return;
    }

    if (inCodeBlock) {
      codeLines.push(rawLine);
      return;
    }

    if (!trimmed) {
      closeList();
      return;
    }

    const headingMatch = trimmed.match(/^#{1,4}\s+(.+)$/);
    if (headingMatch) {
      closeList();
      const h = document.createElement("h4");
      appendInlineMarkdown(h, headingMatch[1]);
      container.appendChild(h);
      return;
    }

    const bulletMatch = rawLine.match(/^\s*[-*]\s+(.+)$/);
    if (bulletMatch) {
      if (!currentList || currentList.tagName !== "UL") {
        closeList();
        currentList = document.createElement("ul");
      }
      const li = document.createElement("li");
      appendInlineMarkdown(li, bulletMatch[1]);
      currentList.appendChild(li);
      return;
    }

    const orderedMatch = rawLine.match(/^\s*\d+\.\s+(.+)$/);
    if (orderedMatch) {
      if (!currentList || currentList.tagName !== "OL") {
        closeList();
        currentList = document.createElement("ol");
      }
      const li = document.createElement("li");
      appendInlineMarkdown(li, orderedMatch[1]);
      currentList.appendChild(li);
      return;
    }

    closeList();
    const p = document.createElement("p");
    appendInlineMarkdown(p, trimmed);
    container.appendChild(p);
  });

  if (inCodeBlock && codeLines.length > 0) {
    const pre = document.createElement("pre");
    const code = document.createElement("code");
    code.textContent = codeLines.join("\n");
    pre.appendChild(code);
    container.appendChild(pre);
  }
  closeList();
}

function appendMessage(role, content, sources = [], extraBubbleClass = "") {
  // Remove welcome placeholder before adding the first real message
  const welcomeBox = messagesContainer.querySelector(".welcome-box");
  if (welcomeBox) {
    welcomeBox.remove();
  }

  const wrapper = document.createElement("div");
  wrapper.className = `message message-${role}`;

  const roleRow = document.createElement("div");
  roleRow.className = "message-role-row";

  const roleLabel = document.createElement("div");
  roleLabel.className = "message-role";
  roleLabel.textContent = role === "user" ? "You" : "DocuChat AI";
  roleRow.appendChild(roleLabel);

  if (role === "assistant" && !extraBubbleClass) {
    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "copy-btn";
    copyBtn.textContent = "Copy";
    copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(content);
        copyBtn.textContent = "Copied!";
        setTimeout(() => {
          copyBtn.textContent = "Copy";
        }, 1500);
      } catch (err) {
        copyBtn.textContent = "Failed";
      }
    });
    roleRow.appendChild(copyBtn);
  }

  const bubble = document.createElement("div");
  bubble.className = `message-bubble ${extraBubbleClass}`.trim();
  if (extraBubbleClass === "thinking-bubble") {
    const dots = document.createElement("span");
    dots.className = "typing-dots";
    for (let i = 0; i < 3; i += 1) {
      dots.appendChild(document.createElement("span"));
    }
    const label = document.createElement("span");
    label.textContent = ` ${content}`;
    bubble.appendChild(dots);
    bubble.appendChild(label);
  } else if (role === "assistant") {
    renderFormattedMarkdown(bubble, content);
  } else {
    bubble.textContent = content;
  }

  wrapper.appendChild(roleRow);
  wrapper.appendChild(bubble);

  // Render expandable source citations under AI answers
  if (role === "assistant" && Array.isArray(sources) && sources.length > 0) {
    const details = document.createElement("details");
    details.className = "sources-box";

    const summary = document.createElement("summary");
    summary.textContent = `View Sources (${sources.length} chunk${sources.length === 1 ? "" : "s"})`;
    details.appendChild(summary);

    sources.forEach((src) => {
      const item = document.createElement("div");
      item.className = "source-item";

      const meta = document.createElement("div");
      meta.className = "source-meta";
      const scorePercent =
        typeof src.score === "number" ? ` • Match ${(src.score * 100).toFixed(0)}%` : "";
      meta.textContent = `Page ${src.page_number} • Chunk #${src.chunk_index + 1}${scorePercent}`;

      const snippet = document.createElement("div");
      snippet.className = "source-snippet";
      snippet.textContent = src.snippet;

      item.appendChild(meta);
      item.appendChild(snippet);
      details.appendChild(item);
    });

    wrapper.appendChild(details);
  }

  messagesContainer.appendChild(wrapper);
  scrollToBottom();
  return wrapper;
}

async function loadMessages() {
  try {
    const response = await fetch(`/api/chats/${chatId}/messages`);
    const data = await response.json();

    if (!response.ok) {
      showError(data.error || "Could not load chat history.");
      messagesContainer.textContent = "";
      return;
    }

    const messages = data.messages || [];
    messagesContainer.textContent = "";

    if (messages.length === 0) {
      renderWelcomeState();
      return;
    }

    messages.forEach((msg) => {
      appendMessage(msg.role, msg.content, msg.sources || []);
    });
  } catch (err) {
    showError("Network error while loading messages.");
  }
}

async function sendQuestion(rawQuestion) {
  const question = rawQuestion.trim();
  if (!question) return;

  hideError();
  sendBtn.disabled = true;
  questionInput.disabled = true;
  questionInput.value = "";

  // Show user's message immediately and add a temporary thinking bubble
  const userMsgEl = appendMessage("user", question);
  const thinkingEl = appendMessage(
    "assistant",
    "Searching PDF chunks and generating answer...",
    [],
    "thinking-bubble"
  );

  try {
    const response = await fetch(`/api/chats/${chatId}/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    const data = await response.json();

    thinkingEl.remove();

    if (!response.ok) {
      // Remove unsaved user bubble on API failure so UI matches DB history
      userMsgEl.remove();
      questionInput.value = question;
      showError(data.error || "Failed to generate an answer.");
      return;
    }

    appendMessage("assistant", data.answer, data.sources || []);

    // Reflect auto-generated title after the very first question
    if (
      chatTitleText.textContent.startsWith("Chat: ") ||
      chatTitleText.textContent === "New Chat"
    ) {
      const shortTitle =
        question.length > 55 ? `${question.slice(0, 55)}...` : question;
      chatTitleText.textContent = shortTitle;
      const activeSidebarTitle = document.querySelector(
        ".sidebar-chat-item.active .sidebar-chat-title"
      );
      if (activeSidebarTitle) {
        activeSidebarTitle.textContent = shortTitle;
      }
    }
  } catch (err) {
    thinkingEl.remove();
    userMsgEl.remove();
    questionInput.value = question;
    showError("Network error while contacting DocuChat server.");
  } finally {
    sendBtn.disabled = false;
    questionInput.disabled = false;
    questionInput.focus();
  }
}

askForm.addEventListener("submit", (event) => {
  event.preventDefault();
  sendQuestion(questionInput.value);
});

// Press Enter to send, Shift+Enter for a newline
questionInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    sendQuestion(questionInput.value);
  }
});

// Interactive 5-MCQ Quiz Generator
function renderQuizCard(questions) {
  const welcomeBox = messagesContainer.querySelector(".welcome-box");
  if (welcomeBox) {
    welcomeBox.remove();
  }

  const card = document.createElement("div");
  card.className = "quiz-card";

  const header = document.createElement("div");
  header.className = "quiz-header";

  const title = document.createElement("h3");
  title.textContent = `Practice Quiz (${questions.length} Questions)`;

  const scoreBadge = document.createElement("span");
  scoreBadge.className = "badge";
  let score = 0;
  let answered = 0;
  scoreBadge.textContent = `Score: 0 / ${questions.length}`;

  header.appendChild(title);
  header.appendChild(scoreBadge);
  card.appendChild(header);

  questions.forEach((q, qIdx) => {
    const qBlock = document.createElement("div");
    qBlock.className = "quiz-question-block";

    const qText = document.createElement("div");
    qText.className = "quiz-question-text";
    qText.textContent = `${qIdx + 1}. ${q.question}`;
    qBlock.appendChild(qText);

    const optionsDiv = document.createElement("div");
    optionsDiv.className = "quiz-options";

    const feedback = document.createElement("div");
    feedback.className = "quiz-feedback hidden";

    let locked = false;
    (q.options || []).forEach((optText, optIdx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "quiz-option";
      btn.textContent = optText;

      btn.addEventListener("click", () => {
        if (locked) return;
        locked = true;
        answered += 1;

        const allBtns = optionsDiv.querySelectorAll(".quiz-option");
        allBtns.forEach((b, idx) => {
          b.disabled = true;
          if (idx === q.correct_index) {
            b.classList.add("correct");
          }
        });

        if (optIdx === q.correct_index) {
          score += 1;
          feedback.className = "quiz-feedback status-success";
          feedback.textContent = `Correct! ${q.explanation || ""} (Page ${q.page_number || "?"})`;
        } else {
          btn.classList.add("wrong");
          feedback.className = "quiz-feedback status-error";
          feedback.textContent = `Not quite. ${q.explanation || ""} (Page ${q.page_number || "?"})`;
        }

        scoreBadge.textContent = `Score: ${score} / ${questions.length}`;
      });

      optionsDiv.appendChild(btn);
    });

    qBlock.appendChild(optionsDiv);
    qBlock.appendChild(feedback);
    card.appendChild(qBlock);
  });

  messagesContainer.appendChild(card);
  scrollToBottom();
}

if (quizBtn) {
  quizBtn.addEventListener("click", async () => {
    hideError();
    quizBtn.disabled = true;
    quizBtn.textContent = "Creating Quiz...";

    const thinkingEl = appendMessage(
      "assistant",
      "Generating 5 practice MCQs from your PDF...",
      [],
      "thinking-bubble"
    );

    try {
      const response = await fetch(`/api/chats/${chatId}/quiz`, { method: "POST" });
      const data = await response.json();
      thinkingEl.remove();

      if (!response.ok) {
        showError(data.error || "Could not generate quiz.");
        return;
      }

      renderQuizCard(data.questions || []);
    } catch (err) {
      thinkingEl.remove();
      showError("Network error while generating quiz.");
    } finally {
      quizBtn.disabled = false;
      quizBtn.textContent = "Quiz Me";
    }
  });
}

if (exportBtn) {
  exportBtn.addEventListener("click", async () => {
    hideError();
    try {
      const response = await fetch(`/api/chats/${chatId}/messages`);
      const data = await response.json();
      const messages = data.messages || [];
      if (messages.length === 0) {
        showError("Ask at least one question before exporting notes.");
        return;
      }

      const lines = [`# ${chatTitleText.textContent.trim()}\n`];
      messages.forEach((m) => {
        const speaker = m.role === "user" ? "Question" : "DocuChat AI";
        lines.push(`## ${speaker}\n${m.content}\n`);
        if (m.role === "assistant" && Array.isArray(m.sources) && m.sources.length > 0) {
          const pages = m.sources.map((s) => `Page ${s.page_number}`).join(", ");
          lines.push(`*Sources: ${pages}*\n`);
        }
      });

      const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `docuchat-notes-${chatId}.md`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      showError("Could not export notes right now.");
    }
  });
}

// Load saved conversation when the page opens
loadMessages();
