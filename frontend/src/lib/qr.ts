import qrcode from "qrcode-generator";

/** An address as a QR code: one SVG path, `size` modules wide.
 *
 *  Built here rather than fetched as an image: it has to survive being
 *  printed at whatever DPI the printer runs, and a rendering service would be
 *  the one thing on an offline instance's page that phones home.
 *
 *  Error correction level M, which tolerates roughly 15% damage. A printout
 *  gets folded, photocopied and coffee-stained, and the size cost over the
 *  lowest level is a few modules. */
export function qrPath(url: string): { d: string; size: number } | null {
  try {
    // Type number 0 = "pick the smallest that fits".
    const qr = qrcode(0, "M");
    qr.addData(url);
    qr.make();
    const count = qr.getModuleCount();
    const parts: string[] = [];
    for (let row = 0; row < count; row++) {
      for (let col = 0; col < count; col++) {
        if (qr.isDark(row, col)) parts.push(`M${col} ${row}h1v1h-1z`);
      }
    }
    return { d: parts.join(""), size: count };
  } catch {
    // A URL too long for any QR version, or anything else the encoder
    // refuses. The address is written out right beside the code, so losing
    // it costs nothing that matters.
    return null;
  }
}
