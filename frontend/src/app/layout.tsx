import type { Metadata } from "next";
import "./globals.css";

import { ServiceWorkerRegister } from "@/components/service-worker-register";

export const metadata: Metadata = {
  title: {
    default: "PulseGrid — Uptime, Synthetic Monitoring & Incidents",
    template: "%s · PulseGrid",
  },
  description:
    "Multi-tenant SaaS platform for uptime monitoring, synthetic checks and incident management.",
  manifest: "/manifest.webmanifest",
  themeColor: [{ media: "(prefers-color-scheme: dark)", color: "#09090b" }],
  appleWebApp: {
    capable: true,
    title: "PulseGrid",
    statusBarStyle: "black-translucent",
  },
  icons: {
    icon: [{ url: "/icons/favicon-32.png", sizes: "32x32", type: "image/png" }],
    apple: "/icons/apple-touch-icon-180.png",
    shortcut: "/icons/favicon-32.png",
  },
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-zinc-950 font-sans">
        <ServiceWorkerRegister />
        {children}
      </body>
    </html>
  );
}
