import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "PulseGrid — Uptime, Synthetic Monitoring & Incidents",
    template: "%s · PulseGrid",
  },
  description:
    "Multi-tenant SaaS platform for uptime monitoring, synthetic checks and incident management.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-zinc-950 font-sans">{children}</body>
    </html>
  );
}