import type { Metadata } from "next";
import "./globals.css";
import { AppProviders } from "@/lib/auth";

export const metadata: Metadata = {
  title: "HOTEL OS AI — Single-Property Hotel Operating System",
  description:
    "Unified PMS, Reception, Restaurant POS, Kitchen Display, Banquet, Housekeeping, GST Finance, AI Workforce & QR Guest Portal.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="font-sans antialiased">
        <AppProviders>{children}</AppProviders>
      </body>
    </html>
  );
}
