"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ApiClient, AuthError } from "@/lib/api";
import { useChat, type ChatMessage } from "@/app/layout";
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

  useEffect(() => {
    const token = sessionStorage.getItem("qb_token");
    const chatId = sessionStorage.getItem("qb_chat_id");
    if (!token || !chatId) {
      router.replace("/");
      return;
    }
  }, [router]);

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
    <main className="min-h-screen w-full max-w-360 mx-auto p-4 space-y-4">
      <h1 className="text-center text-xl font-bold">QuickBasket</h1>
      <Header />

      {error && <p className="text-sm text-red-600 text-center">{error}</p>}

      <p className="text-sm text-center">
        <Link
          href="/tickets"
          className="underline underline-offset-4 text-blue-600 hover:text-blue-700"
        >
          My tickets
        </Link>
      </p>

      <div className="flex-1 overflow-y-auto space-y-3">
        {conversation.map((msg, index) => (
          <div key={index} className="max-w-full">
            {msg.role === "customer" ? (
              <div className="text-right">
                <span className="inline-block text-sm text-gray-700 break-words">
                  {msg.text}
                </span>
              </div>
            ) : (
              <div className="text-left space-y-1">
                <span className="inline-block text-sm text-gray-800 break-words">
                  {msg.text}
                </span>
                {msg.sources && msg.sources.length > 0 && (
                  <p className="text-xs text-gray-500">
                    From: {msg.sources.join(", ")}
                  </p>
                )}
                {msg.ticket && (
                  <p className="text-xs text-gray-500">
                    Ticket {msg.ticket.ticket_id} — {msg.ticket.status}
                  </p>
                )}
              </div>
            )}
          </div>
        ))}
        {sending && (
          <div className="text-left">
            <span className="inline-block text-sm text-gray-500">
              typing…
            </span>
          </div>
        )}
      </div>

      <form onSubmit={sendMessage} className="space-y-2">
        <div className="relative">
          <input
            type="text"
            value={input}
            onChange={(event) => setInput(event.target.value)}
            placeholder="Type your message…"
            disabled={sending}
            className="w-full border border-gray-300 rounded px-3 py-2 text-sm disabled:opacity-50 disabled:cursor-not-allowed"
          />
        </div>
        <button
          type="submit"
          disabled={sending || !input.trim()}
          className="
            w-full
            border border-gray-300 rounded px-3 py-2 text-sm font-medium
            disabled:opacity-50 disabled:cursor-not-allowed
          "
        >
          {sending ? "Sending…" : "Send"}
        </button>
      </form>
    </main>
  );
}
