"use client";

import type { Metadata } from "next";
import "./globals.css";
import {
  createContext,
  useCallback,
  useContext,
  useState,
  type ReactNode,
} from "react";

export interface ChatMessage {
  role: "customer" | "assistant";
  text: string;
  sources?: string[];
  ticket?: { ticket_id: string; status: string };
}

interface ChatContextValue {
  conversation: ChatMessage[];
  appendCustomerMessage: (text: string) => void;
  appendAssistantMessage: (
    text: string,
    sources?: string[],
    ticket?: { ticket_id: string; status: string }
  ) => void;
  setConversation: (messages: ChatMessage[]) => void;
  clearConversation: () => void;
}

const ChatContext = createContext<ChatContextValue | null>(null);

export function ChatProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [conversation, setConversationState] = useState<ChatMessage[]>([]);

  const appendCustomerMessage = useCallback((text: string) => {
    setConversationState((prev) => [...prev, { role: "customer", text }]);
  }, []);

  const appendAssistantMessage = useCallback(
    (
      text: string,
      sources?: string[],
      ticket?: { ticket_id: string; status: string }
    ) => {
      setConversationState((prev) => [
        ...prev,
        { role: "assistant", text, sources, ticket },
      ]);
    },
    []
  );

  const setConversation = useCallback((messages: ChatMessage[]) => {
    setConversationState(messages);
  }, []);

  const clearConversation = useCallback(() => {
    setConversationState([]);
  }, []);

  const value: ChatContextValue = {
    conversation,
    appendCustomerMessage,
    appendAssistantMessage,
    setConversation,
    clearConversation,
  };

  return (
    <ChatContext.Provider value={value}>
      <html lang="en">
        <body>{children}</body>
      </html>
    </ChatContext.Provider>
  );
}

export const useChat = () => {
  const ctx = useContext(ChatContext);
  if (!ctx) {
    throw new Error("useChat must be used within a ChatProvider");
  }
  return ctx;
};

export const metadata: Metadata = {
  title: "QuickBasket Customer Chat",
  description: "QuickBasket customer web chat",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: ReactNode;
}>) {
  return (
    <ChatProvider>
      <html lang="en">
        <body>{children}</body>
      </html>
    </ChatProvider>
  );
}
