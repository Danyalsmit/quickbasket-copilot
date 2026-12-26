"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { ApiClient } from "@/lib/api";
import { useChat } from "@/app/layout";

const api = new ApiClient({
  onUnauthorized: () => {
    // The login screen has no active session to clear. A 401 from login is
    // surfaced as the backend's message by api.login(); this handler is only
    // reached for non-login 401s, which do not occur on this screen.
  },
});

export default function LoginPage() {
  const router = useRouter();
  const { clearConversation } = useChat();
  const [customerId, setCustomerId] = useState("");
  const [last4, setLast4] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const response = await api.login(customerId.trim(), last4.trim());
      // Store the session token for the browser tab session.
      sessionStorage.setItem("qb_token", response.token);
      // Clear any previous conversation so the next customer on this tab
      // never sees it.
      clearConversation();
      // Create a new unique chat ID for this login and go to the chat screen.
      const chatId = `chat-${Date.now()}-${Math.random()
        .toString(36)
        .slice(2, 8)}`;
      sessionStorage.setItem("qb_chat_id", chatId);
      router.replace(`/chat`);
    } catch (err) {
      if (err instanceof Error) {
        // Login failures surface the backend's message, which is identical
        // whether the customer ID or the digits were wrong.
        setError(err.message);
      } else {
        setError("Could not reach the backend. Please try again later.");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="min-h-screen w-full max-w-360 mx-auto p-4">
      <form onSubmit={handleSubmit} className="space-y-4">
        <h1 className="text-center text-xl font-bold">QuickBasket</h1>
        <p className="text-center text-sm text-gray-600">
          Log in with your customer ID and the last 4 digits of your phone
          number.
        </p>

        <div className="space-y-2">
          <label className="block text-sm font-medium">Customer ID</label>
          <input
            type="text"
            value={customerId}
            onChange={(event) => setCustomerId(event.target.value)}
            placeholder="e.g. C-101"
            disabled={loading}
            className="w-full border border-gray-300 rounded px-3 py-2 text-sm"
          />
        </div>

        <div className="space-y-2">
          <label className="block text-sm font-medium">
            Last 4 phone digits
          </label>
          <input
            type="text"
            value={last4}
            onChange={(event) => setLast4(event.target.value)}
            placeholder="e.g. 4567"
            maxLength={4}
            disabled={loading}
            className="w-full border border-gray-300 rounded px-3 py-2 text-sm"
          />
        </div>

        {error && (
          <p className="text-sm text-red-600 text-center">{error}</p>
        )}

        <button
          type="submit"
          disabled={loading}
          className="
            w-full
            border border-gray-300 rounded px-3 py-2 text-sm font-medium
            disabled:opacity-50 disabled:cursor-not-allowed
          "
        >
          {loading ? "Signing in…" : "Log in"}
        </button>
      </form>
    </main>
  );
}
