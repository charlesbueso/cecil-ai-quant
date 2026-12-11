/** Notification links are either a Cecil screen ("/ideas/?alert=3") or, for news alerts,
 *  the article itself. Screens open in the app; articles open in a new tab. */
export function isExternal(link: string): boolean {
  return /^https?:\/\//i.test(link);
}

export function openLink(link: string, push: (href: string) => void): void {
  if (isExternal(link)) window.open(link, "_blank", "noopener,noreferrer");
  else if (link.startsWith("/")) push(link);
}
