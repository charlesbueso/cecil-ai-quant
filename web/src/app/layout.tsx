import type { Metadata, Viewport } from "next";
import { DM_Sans, Fraunces } from "next/font/google";
import { Suspense } from "react";
import { AppProvider } from "@/components/AppProvider";
import { Splash } from "@/components/Splash";
import { Toaster } from "@/components/Toaster";
import "./globals.css";

const dmSans = DM_Sans({ variable: "--font-dm-sans", subsets: ["latin"] });
const fraunces = Fraunces({
  variable: "--font-fraunces",
  subsets: ["latin"],
  axes: ["SOFT", "WONK", "opsz"],
});

const DESCRIPTION = "Tu analista de inversiones. Ideas concretas, con números y sin rodeos.";

export const metadata: Metadata = {
  metadataBase: new URL("https://cecil.carlosbuesojr.com"),
  title: "Cecil",
  description: DESCRIPTION,
  // Link previews (WhatsApp, iMessage, Slack, X). Cards come from web/scripts/make-og.py.
  openGraph: {
    type: "website",
    siteName: "Cecil",
    locale: "es_MX",
    title: "Cecil",
    description: DESCRIPTION,
    images: [{ url: "/og/cecil.jpg", width: 1200, height: 630, alt: "Cecil, con el retrato de Facundo" }],
  },
  twitter: { card: "summary_large_image", title: "Cecil", description: DESCRIPTION, images: ["/og/cecil.jpg"] },
  icons: { icon: "/brand/favicon.ico", apple: "/brand/apple-touch-icon.png" },
  manifest: "/manifest.webmanifest",
  appleWebApp: { capable: true, title: "Cecil", statusBarStyle: "default" },
  formatDetection: { telephone: false },
  robots: { index: false, follow: false },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  // Use the whole screen on notched phones (we pad with safe-area insets), and let
  // Android shrink the layout when the keyboard opens so the composer stays visible.
  viewportFit: "cover",
  interactiveWidget: "resizes-content",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f3ead3" },
    { media: "(prefers-color-scheme: dark)", color: "#18203a" },
  ],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${dmSans.variable} ${fraunces.variable} h-full`}>
      <body className="min-h-dvh">
        <Suspense fallback={<Splash />}>
          <AppProvider>
            {children}
            <Toaster />
          </AppProvider>
        </Suspense>
      </body>
    </html>
  );
}
