import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "Search engine",
  description: "Semantic search over Reddit and arXiv",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
