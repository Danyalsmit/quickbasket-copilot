"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ApiClient, AuthError } from "@/lib/api";
import { useChat } from "@/components/ChatContext";
import Header from "@/components/Header";

const api = new ApiClient({
  onUnauthorized: () => {
    // The API client already cleared the token. Redirect handled below.
  },
});

export default function TicketsPage() {
  const router = useRouter();
  const { clearConversation } = useChat();
  const [tickets, setTickets] = useState<Array<{
    ticket_id: string;
    status: string;
    summary: string;
    order_id: string | null;
    staff_reply: string | null;
  }>>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = sessionStorage.getItem("qb_token");
    if (!token) {
      router.replace("/");
      return;
    }
    api
      .tickets()
      .then((response) => {
        setTickets(response.tickets);
        setLoading(false);
      })
      .catch((err) => {
        if (err instanceof AuthError) {
          // 401: API client already cleared the token. Clear the
          // conversation so the next customer on this tab never sees it,
          // then return to login.
          clearConversation();
          router.replace("/");
          return;
        }
        if (err instanceof Error) {
          setError(err.message);
        } else {
          setError("Sorry, I could not load your tickets. Please try again later.");
        }
        setLoading(false);
      });
  }, [router]);

  if (loading) {
    return (
      <main className="content-page">
        <Header currentPage="tickets" showTalkToPerson={false} />
        <section className="tickets-content">
          <h1 className="tickets-heading">My tickets</h1>
          <p className="loading-message">Loading your tickets…</p>
        </section>
      </main>
    );
  }

  return (
    <main className="content-page">
      <Header currentPage="tickets" showTalkToPerson={false} />
      <section className="tickets-content" aria-labelledby="tickets-heading">
        <h1 id="tickets-heading" className="tickets-heading">
          My tickets
        </h1>

        {error && (
          <p className="error-banner" role="alert">
            {error}
          </p>
        )}

        {tickets.length === 0 && !error && (
          <p className="empty-tickets">No tickets yet.</p>
        )}

        {tickets.map((ticket) => (
          <article key={ticket.ticket_id} className="ticket-card">
            <div className="ticket-card-heading">
              <h2 className="ticket-number">Ticket {ticket.ticket_id}</h2>
              <span className="status-badge">
                {ticket.status.replaceAll("_", " ")}
              </span>
            </div>
            <p className="ticket-summary">{ticket.summary}</p>
            {ticket.order_id && (
              <p className="ticket-order">Order {ticket.order_id}</p>
            )}
            {ticket.staff_reply && (
              <div className="staff-reply">
                <span className="staff-reply-label">Staff reply</span>
                <p className="staff-reply-text">{ticket.staff_reply}</p>
              </div>
            )}
          </article>
        ))}
      </section>
    </main>
  );
}
