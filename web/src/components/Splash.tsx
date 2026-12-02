import { Logo } from "./Logo";

/** Static first paint (also the prerendered HTML) while the app boots in the browser. */
export function Splash() {
  return (
    <div className="grid min-h-dvh place-items-center">
      <span className="animate-breathe">
        <Logo size={88} />
      </span>
    </div>
  );
}
