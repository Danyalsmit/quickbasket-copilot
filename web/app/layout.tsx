import type { Metadata } from "next";
import "./globals.css";
import { ChatProvider } from "@/components/ChatContext";

export const metadata: Metadata = {
  title: "QuickBasket Customer Chat",
  description: "QuickBasket customer web chat",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>
        <ChatProvider>{children}</ChatProvider>
      </body>
    </html>
  );
}
