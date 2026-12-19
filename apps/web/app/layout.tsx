import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Kuwenta",
  description: "AI back office for Philippine small businesses, built for their accountants.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
