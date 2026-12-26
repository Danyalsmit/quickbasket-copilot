"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ApiClient, AuthError } from "@/lib/api";
import { useChat } from "@/app/layout";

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
      <main className="min-h-screen w-full max-w-360 mx-auto p-4">
        <h1 className="text-center text-xl font-bold">My tickets</h1>
        <p className="text-sm text-gray-500 text-center">Loading…</p>
      </main>
    );
  }

  return (
    <main className="min-h-screen w-full max-w-360 mx-auto p-4 space-y-4">
      <h1 className="text-center text-xl font-bold">My tickets</h1>

      {error && <p className="text-sm text-red-600 text-center">{error}</p>}

      {tickets.length === 0 && !error && (
        <p className="text-sm text-gray-500 text-center">No tickets yet.</p>
      )}

      {tickets.map((ticket) => (
        <section
          key={ticket.ticket_id}
          className="border border-gray-200 rounded p-3 space-y-1"
        >
          <h2 className="text-sm font-medium">
            Ticket {ticket.ticket_id} — {ticket.status}
          </h2>
          <p className="text-sm text-gray-700">{ticket.summary}</p>
          {ticket.order_id && (
            <p className="text-xs text-gray-500">
              Order: {ticket.order_id}
            </p>
          )}
          {ticket.staff_reply && (
            <p className="text-sm text-gray-700">
              Staff reply: {ticket.staff_reply}
            </p>
          )}
        </section>
      ))}

      <p className="text-sm text-center">
        <Link
          href="/chat"
          className="underline underline-offset-4 text-blue-600 hover:text-blue-700"
        >
          Back to chat
        </Link>
      </p>
    </main>
  );
}
