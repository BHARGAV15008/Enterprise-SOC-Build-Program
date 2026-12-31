import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { Toaster } from "@/components/ui/toaster";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "HSb SOC Operations Center",
  description:
    "Enterprise SOC + Network Operations platform — 11 dashboard sections covering security, topology, AIOps, compliance, and governance.",
  keywords: [
    "SOC",
    "Security Operations Center",
    "MITRE ATT&CK",
    "Sigma",
    "Wazuh",
    "Network Topology",
    "AIOps",
    "MTTD",
    "MTTR",
    "Compliance",
    "SOC 2",
    "ISO 27001",
  ],
  authors: [{ name: "HSb SOC Program" }],
  manifest: "/manifest.json",
  icons: {
    icon: "https://z-cdn.chatglm.cn/z-ai/static/logo.svg",
  },
  openGraph: {
    title: "HSb SOC Operations Center",
    description: "Enterprise SOC + Network Operations platform",
    siteName: "HSb SOC",
    type: "website",
  },
  twitter: {
    card: "summary_large_image",
    title: "HSb SOC Operations Center",
    description: "Enterprise SOC + Network Operations platform",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body
        className={`${geistSans.variable} ${geistMono.variable} antialiased bg-background text-foreground`}
      >
        {children}
        <Toaster />
      </body>
    </html>
  );
}
