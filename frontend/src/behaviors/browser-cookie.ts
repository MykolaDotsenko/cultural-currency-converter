const YEAR_IN_SECONDS = 31_536_000;

/** One word about this device that the server reads with the next page. Empty forgets it. */
export function rememberInBrowser(name: string, value: string): void {
  const secure = window.location.protocol === "https:" ? "; Secure" : "";
  // biome-ignore lint/suspicious/noDocumentCookie: Cookie Store is missing in some supported browsers.
  document.cookie = `${name}=${value}; Path=/; SameSite=Lax; Max-Age=${value ? YEAR_IN_SECONDS : 0}${secure}`;
}
