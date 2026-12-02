import Link from "next/link";

export default function NotFound() {
  return (
    <main className="grid min-h-dvh place-items-center px-6 text-center">
      <div>
        <p className="font-display text-8xl font-black">404</p>
        <p className="mt-3 text-muted">This page doesn&apos;t exist. · Esta página no existe.</p>
        <Link href="/" className="btn btn-quiet mt-6">
          Cecil
        </Link>
      </div>
    </main>
  );
}
