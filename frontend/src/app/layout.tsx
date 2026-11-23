import "@fontsource-variable/newsreader";
import "@fontsource-variable/public-sans";
import "./globals.css";

import type { Metadata, Viewport } from "next";
import Image from "next/image";
import Link from "next/link";

import { AuthNav } from "@/components/AuthNav";

export const metadata: Metadata = {
  title: { default: "SkillBridge AI", template: "%s | SkillBridge AI" },
  description:
    "See which skills your resume shows for a role, with the sentence behind each one and free resources for the gaps.",
  manifest: "/manifest.webmanifest",
  icons: { apple: "/icons/apple-touch-icon.png" },
  appleWebApp: { capable: true, title: "SkillBridge" },
};

export const viewport: Viewport = {
  themeColor: "#0b3b5b",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-10 focus:bg-white focus:px-4 focus:py-2"
        >
          Skip to content
        </a>
        <header className="border-b border-rule">
          <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-4">
            <Link href="/" className="flex items-center gap-3 font-document text-xl font-medium">
              <Image src="/icons/icon-192.png" alt="" width={32} height={32} unoptimized />
              SkillBridge AI
            </Link>
            <nav aria-label="Main" className="flex items-center gap-4">
              <Link href="/analyze" className="rounded-sm px-2 py-1 font-semibold underline underline-offset-4">
                Analyze
              </Link>
              <AuthNav />
            </nav>
          </div>
        </header>
        <main id="main" className="mx-auto max-w-6xl px-5">
          {children}
        </main>
        <footer className="mt-8 border-t border-rule">
          <p className="mx-auto max-w-6xl px-5 py-6 text-sm text-ink-soft">
            SkillBridge AI is a student prototype. It reads keywords, so treat a result as a starting point, not a verdict.
          </p>
        </footer>
      </body>
    </html>
  );
}
