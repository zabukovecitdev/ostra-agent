/**
 * Tells if a URL is a full http or https link.
 *
 * @param url - The URL to check.
 * @returns True if the page can show the URL as a link.
 */
export function isSafeHref(url: string): boolean {
  return ['http:', 'https:'].includes(URL.parse(url)?.protocol ?? '')
}

/**
 * Gets the host name of a URL, without "www.".
 *
 * @param url - The URL of a page.
 * @returns The host name. If the URL is not correct, the same text.
 */
export function hostname(url: string): string {
  return URL.parse(url)?.hostname.replace(/^www\./, '') ?? url
}
