import type { Metadata } from "next";

// Shared links land here (WhatsApp shows this preview), so it gets its own card.
const title = "Te invitaron a Cecil";
const description = "Tu analista de inversiones. Crea tu cuenta en un minuto.";

export const metadata: Metadata = {
  title,
  description,
  openGraph: {
    title,
    description,
    images: [{ url: "/og/invite.jpg", width: 1200, height: 630, alt: "Invitación a Cecil" }],
  },
  twitter: { card: "summary_large_image", title, description, images: ["/og/invite.jpg"] },
};

export default function Layout({ children }: LayoutProps<"/invite">) {
  return children;
}
