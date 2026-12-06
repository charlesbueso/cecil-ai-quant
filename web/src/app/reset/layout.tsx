import type { Metadata } from "next";

// Shared links land here (WhatsApp shows this preview), so it gets its own card.
const title = "Tu acceso a Cecil";
const description = "Pon tu contraseña y entra. Tus conversaciones te esperan.";

export const metadata: Metadata = {
  title,
  description,
  openGraph: {
    title,
    description,
    images: [{ url: "/og/access.jpg", width: 1200, height: 630, alt: "Tu acceso a Cecil" }],
  },
  twitter: { card: "summary_large_image", title, description, images: ["/og/access.jpg"] },
};

export default function Layout({ children }: LayoutProps<"/reset">) {
  return children;
}
