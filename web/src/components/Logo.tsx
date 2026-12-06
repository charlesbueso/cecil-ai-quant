/* eslint-disable @next/next/no-img-element */

/** Facundo - Cecil's face, cut out along his silhouette (scripts/make-logo.py). Small sizes use a tighter head crop. */
export function Logo({ size = 36, className = "" }: { size?: number; className?: string }) {
  const src = size <= 56 ? "/brand/facundo-badge-sm.webp" : "/brand/facundo-badge.webp";
  return (
    <img
      src={src}
      alt=""
      width={size}
      height={size}
      className={`shrink-0 select-none ${className}`}
      draggable={false}
    />
  );
}

export function Wordmark({ size = 38 }: { size?: number }) {
  return (
    <span className="flex items-center gap-2.5">
      <Logo size={size} />
      <span className="font-display text-[1.45rem] leading-none font-black tracking-tight">
        Cecil
      </span>
    </span>
  );
}
