"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { ApiClient } from "@/lib/api";
import { useChat } from "@/components/ChatContext";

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
    <main className="login-page">
      <section className="login-card" aria-labelledby="login-heading">
        <h1 id="login-heading" className="login-brand">
          QuickBasket
        </h1>
        <p className="login-intro">
          Ask us about your orders, delivery, and products.
        </p>
        <form onSubmit={handleSubmit} className="login-form">
          <div className="field">
            <label htmlFor="customer-id">Customer ID</label>
            <input
              id="customer-id"
              type="text"
              value={customerId}
              onChange={(event) => setCustomerId(event.target.value)}
              placeholder="e.g. C-101"
              disabled={loading}
              className="text-input"
              autoComplete="username"
            />
          </div>

          <div className="field">
            <label htmlFor="last-four">Last 4 phone digits</label>
            <input
              id="last-four"
              type="text"
              value={last4}
              onChange={(event) => setLast4(event.target.value)}
              placeholder="e.g. 4567"
              maxLength={4}
              disabled={loading}
              className="text-input"
              inputMode="numeric"
              autoComplete="off"
            />
          </div>

          {error && (
            <p className="error-banner" role="alert">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={loading}
            className="primary-button login-submit"
          >
            {loading ? "Signing in…" : "Log in"}
          </button>
        </form>
      </section>
    </main>
  );
}
