/** Bytes as a person reads them. Binary units, because that is what a disk
 *  and a container report; one decimal place, because the difference between
 *  4 MB and 4.3 MB is the only precision anyone acts on here. */
export function humanBytes(bytes: number, locale: string): string {
  if (!bytes) return "0 B";
  const units = ["B", "KiB", "MiB", "GiB", "TiB"];
  const exponent = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  const value = bytes / 1024 ** exponent;
  return `${value.toLocaleString(locale, { maximumFractionDigits: exponent === 0 ? 0 : 1 })} ${units[exponent]}`;
}
