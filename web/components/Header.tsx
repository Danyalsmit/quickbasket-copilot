"use client";

import { useCallback, useState } from "react";
import { useRouter } from "next/navigation";
import { ApiClient, AuthError } from "@/lib/api";
import { useChat } from "@/app/layout";

const api = new ApiClient({
  onUnauthorized: () => {
    // Handled by each action's catch block.
  },
});

export default function Header() {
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
    <header className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 p-2 border-b border-gray-200 bg-white">
      <div className="flex flex-col sm:flex-row gap-2 w-full sm:w-auto">
        <button
          onClick={newChat}
          disabled={sending}
          className="
            w-full sm:w-auto
            border border-gray-300 rounded px-3 py-2 text-sm font-medium
            disabled:opacity-50 disabled:cursor-not-allowed
          "
        >
          New chat
        </button>
        <button
          onClick={talkToPerson}
          disabled={sending}
          className="
            w-full sm:w-auto
            border border-gray-300 rounded px-3 py-2 text-sm font-medium
            disabled:opacity-50 disabled:cursor-not-allowed
          "
        >
          Talk to a person
        </button>
      </div>
      <button
        onClick={logout}
        disabled={sending}
        className="
          w-full sm:w-auto
          border border-gray-300 rounded px-3 py-2 text-sm font-medium text-red-600
          disabled:opacity-50 disabled:cursor-not-allowed
        "
      >
        Log out
      </button>
    </header>
  );
}
