/* Link dieu huong sang app anh em. Cau hinh de trong => cung hostname dang mo, cong mac dinh. */
export function resolveUiLink(configured: string | undefined, defaultPort: number, loc: Pick<Location, "protocol" | "hostname"> = window.location): string {
  const c = (configured ?? "").trim();
  if (c) return c;
  const host = loc.hostname.includes(":") ? `[${loc.hostname}]` : loc.hostname; // IPv6
  return `${loc.protocol}//${host}:${defaultPort}`;
}
