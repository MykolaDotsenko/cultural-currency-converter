/** The page's language is the first part of its address; English has none. */

const PREFIX = /^\/uk(?=\/|$)/;

/** The same path without its language, to compare it with a known one. */
export function barePath(path: string): string {
  return path.replace(PREFIX, "") || "/";
}

/** A path of this site in the language of the current page. */
export function localPath(path: string): string {
  return (PREFIX.exec(window.location.pathname)?.[0] ?? "") + path;
}

/** Pages change their address while they are used, so the link is made at the last moment. */
export function followAddressInLanguageLinks(): void {
  document.addEventListener("click", (event) => {
    const target = event.target;
    if (!(target instanceof Element)) return;
    const link = target.closest<HTMLAnchorElement>("a[data-language-prefix]");
    // After a sent form the address would not open the same page, so the server's link stays.
    if (!link || link.dataset.languageFixed !== undefined) return;
    const { pathname, search, hash } = window.location;
    link.href = (link.dataset.languagePrefix ?? "") + barePath(pathname) + search + hash;
  });
}
