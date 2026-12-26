"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ApiClient, AuthError } from "@/lib/api";
import { useChat, type ChatMessage } from "@/components/ChatContext";
import Header from "@/components/Header";

const api = new ApiClient({
  onUnauthorized: () => {
    // The API client already cleared the token. The redirect to login is
    // handled in the catch block below via router.replace("/").
  },
});

export default function ChatPage() {
  const router = useRouter();
  const { conversation, appendCustomerMessage, appendAssistantMessage, clearConversation } =
    useChat();
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const newestMessageRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const token = sessionStorage.getItem("qb_token");
    const chatId = sessionStorage.getItem("qb_chat_id");
    if (!token || !chatId) {
      router.replace("/");
      return;
    }
  }, [router]);

  useEffect(() => {
    newestMessageRef.current?.scrollIntoView({
      behavior: "smooth",
      block: "end",
    });
  }, [conversation, sending]);

  const sendMessage = useCallback(
    async (event: React.FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      const message = input.trim();
      if (!message) {
        return; // ignore empty / whitespace-only messages
      }
      const chatId = sessionStorage.getItem("qb_chat_id");
      if (!chatId) {
        router.replace("/");
        return;
      }

      setError(null);
      setSending(true);
      appendCustomerMessage(message);
      setInput("");

      try {
        const response = await api.chat(chatId, message);
        appendAssistantMessage(
          response.reply,
          response.sources,
          response.ticket ?? undefined
        );
      } catch (err) {
        if (err instanceof AuthError) {
          // 401: clear everything so the next customer on this tab never sees
          // this conversation, then return to login.
          sessionStorage.removeItem("qb_token");
          sessionStorage.removeItem("qb_chat_id");
          clearConversation();
          router.replace("/");
          return;
        }
        if (err instanceof Error) {
          // Safe message from the API client, never a raw error.
          setError(err.message);
        } else {
          setError("Sorry, I could not complete that request. Please try again later.");
        }
      } finally {
        setSending(false);
      }
    },
    [input, router, appendCustomerMessage, appendAssistantMessage]
  );

  return (
    <main className="chat-page">
      <Header />

      {error && (
        <p className="error-banner chat-error" role="alert">
          {error}
        </p>
      )}

      <section
        className="conversation"
        aria-label="Conversation"
        aria-live="polite"
      >
        {conversation.length === 0 ? (
          <div className="conversation-empty">
            <h1>How can we help?</h1>
            <p>Choose a question or write your own message.</p>
            <div className="example-questions">
              {[
                "Where is my order?",
                "How much is delivery?",
                "Can I pay with card?",
              ].map((question) => (
                <button
                  key={question}
                  type="button"
                  className="example-question"
                  onClick={() => setInput(question)}
                >
                  {question}
                </button>
              ))}
            </div>
          </div>
        ) : (
          conversation.map((msg: ChatMessage, index: number) => (
            <article
              key={index}
              className={`message-row ${msg.role}`}
            >
              <div className="message-content">
                <div className="message-bubble">
                  <p className="message-text">{msg.text}</p>
                </div>
                {msg.role === "assistant" &&
                  ((msg.sources && msg.sources.length > 0) || msg.ticket) && (
                    <div className="message-meta">
                      {msg.sources && msg.sources.length > 0 && (
                        <p className="source-text">
                          From: {msg.sources.join(", ")}
                        </p>
                      )}
                      {msg.ticket && (
                        <span className="ticket-badge">
                          Ticket {msg.ticket.ticket_id} — {msg.ticket.status}
                        </span>
                      )}
                    </div>
                  )}
              </div>
            </article>
          ))
        )}
        {sending && (
          <div className="message-row assistant">
            <span className="typing-bubble">typing…</span>
          </div>
        )}
        <div ref={newestMessageRef} />
      </section>

      <form onSubmit={sendMessage} className="composer">
        <input
          type="text"
          value={input}
          onChange={(event) => setInput(event.target.value)}
          placeholder="Type your message…"
          disabled={sending}
          className="text-input"
          aria-label="Your message"
        />
        <button
          type="submit"
          disabled={sending || !input.trim()}
          className="primary-button send-button"
        >
          {sending ? "Sending…" : "Send"}
        </button>
      </form>
    </main>
  );
}
