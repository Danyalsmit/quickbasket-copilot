"use client";

import { useCallback, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiClient, AuthError } from "@/lib/api";
import { useChat } from "@/components/ChatContext";

const api = new ApiClient({
  onUnauthorized: () => {
    // Handled by each action's catch block.
  },
});

interface HeaderProps {
  currentPage?: "chat" | "tickets";
  showTalkToPerson?: boolean;
}

export default function Header({
  currentPage = "chat",
  showTalkToPerson = true,
}: HeaderProps) {
  const router = useRouter();
  const { appendCustomerMessage, appendAssistantMessage, clearConversation } =
    useChat();
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const talkToPerson = useCallback(async () => {
    const chatId = sessionStorage.getItem("qb_chat_id");
    if (!chatId) {
      router.replace("/");
      return;
    }
    const message = "I want to talk to a person";
    setError(null);
    setSending(true);
    appendCustomerMessage(message);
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
        // this conversation, then return to the login screen.
        sessionStorage.removeItem("qb_token");
        sessionStorage.removeItem("qb_chat_id");
        clearConversation();
        router.replace("/");
        return;
      }
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Sorry, I could not complete that request. Please try again later.");
      }
    } finally {
      setSending(false);
    }
  }, [appendCustomerMessage, appendAssistantMessage, clearConversation, router]);

  const newChat = useCallback(() => {
    const chatId = `chat-${Date.now()}-${Math.random()
      .toString(36)
      .slice(2, 8)}`;
    sessionStorage.setItem("qb_chat_id", chatId);
    clearConversation();
  }, [clearConversation]);

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } catch {
      // Ignore API errors; always log out.
    }
    sessionStorage.removeItem("qb_token");
    sessionStorage.removeItem("qb_chat_id");
    clearConversation();
    router.replace("/");
  }, [clearConversation, router]);

  return (
    <header className="app-header" role="banner">
      <div className="top-bar">
        <Link className="brand" href="/chat">
          QuickBasket
        </Link>
        <nav className="top-actions" aria-label="Chat navigation">
          <Link
            className="header-button"
            href={currentPage === "chat" ? "/tickets" : "/chat"}
          >
            {currentPage === "chat" ? "My tickets" : "Back to chat"}
          </Link>
          <button
            type="button"
            onClick={newChat}
            disabled={sending}
            className="header-button"
          >
            New chat
          </button>
          <button
            type="button"
            onClick={logout}
            disabled={sending}
            className="header-button"
          >
            Log out
          </button>
        </nav>
      </div>
      {showTalkToPerson && (
        <button
          type="button"
          onClick={talkToPerson}
          disabled={sending}
          className="handover-button"
        >
          Talk to a person
        </button>
      )}
      {error && (
        <p className="error-banner header-error" role="alert">
          {error}
        </p>
      )}
    </header>
  );
}
