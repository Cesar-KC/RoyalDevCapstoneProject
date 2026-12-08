import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";

// Shared looks (same values as the other pages)
const NAVY = "text-[#1b2559]";
const MAX_LENGTH = 500; // same limit as ChatRequest on the backend
const HISTORY_MAX_PAIRS = 3; // backend accepts up to 6 earlier messages
const ASSISTANT_MAX_LENGTH = 4000; // same limit as ChatTurn on the backend

const SUGGESTIONS = [
  "How am I doing this month?",
  "Where am I spending the most?",
  "Tips to save more?",
];

// The user's local month, e.g. "2026-11" (same as the other pages)
function currentMonth() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

// Earlier exchanges to send with the next question: only user messages that got an
// assistant reply (skips error bubbles), so roles always alternate user -> assistant
function buildHistory(messages) {
  const history = [];
  for (let i = 0; i < messages.length - 1; i++) {
    if (messages[i].role === "user" && messages[i + 1].role === "assistant") {
      history.push(
        { role: "user", content: messages[i].text },
        // Array.from counts characters like Python, so an emoji is never cut in half
        { role: "assistant", content: Array.from(messages[i + 1].text).slice(0, ASSISTANT_MAX_LENGTH).join("") },
      );
    }
  }
  return history.slice(-HISTORY_MAX_PAIRS * 2);
}

const BUBBLE = {
  user: "ml-auto rounded-br-md bg-[#3563e3] text-white",
  assistant: "mr-auto rounded-bl-md bg-slate-100 text-slate-800",
  error: "mr-auto rounded-bl-md bg-red-50 text-red-700",
};

// Right-side chat panel. Navbar decides when it's open; messages last until the page changes.
function AssistantPanel({ open, onClose }) {
  const navigate = useNavigate();
  const [messages, setMessages] = useState([]); // { id, role: "user" | "assistant" | "error", text }
  const [input, setInput] = useState("");
  const [waiting, setWaiting] = useState(false);
  const nextId = useRef(1);
  const inputRef = useRef(null);
  const endRef = useRef(null);

  // Focus the input when the panel opens; Escape closes it
  useEffect(() => {
    if (!open) return;
    inputRef.current?.focus();
    function handleKey(event) {
      if (event.key === "Escape") onClose();
    }
    document.addEventListener("keydown", handleKey);
    return () => document.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  // Keep the newest message in view
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [messages, waiting]);

  function addMessage(role, text) {
    const id = nextId.current++;
    setMessages((current) => [...current, { id, role, text }]);
  }

  async function sendMessage(text) {
    const message = text.trim();
    if (!message || waiting) return;

    const history = buildHistory(messages); // before the new message is added
    addMessage("user", message);
    setInput("");
    setWaiting(true);

    try {
      const response = await fetch("/api/chatbot", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, month: currentMonth(), history }),
      });

      if (response.status === 200) {
        const data = await response.json();
        addMessage("assistant", data.reply);
      } else if (response.status === 401) {
        navigate("/login", { replace: true });
      } else if (response.status === 422) {
        addMessage("error", `Please enter a message (up to ${MAX_LENGTH} characters).`);
      } else if (response.status === 503) {
        addMessage("error", "The assistant is unavailable right now. Please try again later.");
      } else {
        addMessage("error", "Something went wrong. Please try again.");
      }
    } catch {
      addMessage("error", "Could not reach the server. Is the backend running?");
    } finally {
      setWaiting(false);
    }
  }

  function handleSubmit(event) {
    event.preventDefault();
    sendMessage(input);
  }

  return (
    <aside
      id="assistant-panel"
      aria-label="Royal Budget Assistant"
      aria-hidden={!open}
      inert={!open}
      className={`fixed inset-y-0 right-0 z-50 flex w-full flex-col border-l border-slate-200 bg-white transition-transform duration-200 motion-reduce:transition-none lg:w-[400px] ${
        open ? "translate-x-0 shadow-2xl" : "translate-x-full"
      }`}
    >
      <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
        <h2 className={`text-lg font-semibold ${NAVY}`}>Royal Budget Assistant</h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close assistant"
          className="rounded-full p-2 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900"
        >
          <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <path d="M6 6l12 12M18 6L6 18" strokeLinecap="round" />
          </svg>
        </button>
      </div>

      <p className="border-b border-slate-100 bg-slate-50 px-5 py-2 text-xs text-slate-500">
        Uses your budget, this month's transactions and your 6-month trend. Not financial advice.
      </p>

      <div className="flex-1 overflow-y-auto px-5 py-4" aria-live="polite">
        {messages.length === 0 && (
          <div>
            <p className={`text-2xl font-medium leading-tight ${NAVY}`}>How can I help with your budget?</p>
            <div className="mt-5 flex flex-col items-start gap-2">
              {SUGGESTIONS.map((suggestion) => (
                <button
                  key={suggestion}
                  type="button"
                  onClick={() => sendMessage(suggestion)}
                  className="rounded-full bg-blue-50 px-4 py-2 text-left text-sm font-medium text-[#3563e3] transition hover:bg-blue-100"
                >
                  {suggestion}
                </button>
              ))}
            </div>
          </div>
        )}

        <div className="flex flex-col gap-3">
          {messages.map((m) => (
            // {m.text} is plain text: React escapes it, so a reply can never inject HTML
            <p
              key={m.id}
              className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${BUBBLE[m.role]}`}
            >
              {m.text}
            </p>
          ))}
          {waiting && (
            <p className={`max-w-[85%] animate-pulse rounded-2xl px-4 py-2.5 text-sm ${BUBBLE.assistant}`}>
              Thinking…
            </p>
          )}
          <div ref={endRef} />
        </div>
      </div>

      <form onSubmit={handleSubmit} className="border-t border-slate-200 p-4">
        <div className="flex gap-2">
          <input
            ref={inputRef}
            value={input}
            onChange={(event) => setInput(event.target.value)}
            maxLength={MAX_LENGTH}
            placeholder="Ask about your budget"
            aria-label="Message the assistant"
            className="min-w-0 flex-1 rounded-xl border border-slate-200 px-4 py-3 text-base text-slate-900 outline-none focus:border-blue-500 focus:ring-4 focus:ring-blue-100"
          />
          <button
            type="submit"
            disabled={waiting || !input.trim()}
            className="rounded-xl bg-[#3563e3] px-5 font-semibold text-white transition hover:bg-[#2b54cc] disabled:opacity-50"
          >
            Send
          </button>
        </div>
        {input.length > MAX_LENGTH - 100 && (
          <p className="mt-2 text-right text-xs text-slate-500">
            {input.length}/{MAX_LENGTH}
          </p>
        )}
      </form>
    </aside>
  );
}

export default AssistantPanel;