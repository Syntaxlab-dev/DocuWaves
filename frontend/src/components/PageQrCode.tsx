import { useMemo } from "react";
import { Dialog } from "@/components/ui/dialog";
import { useI18n } from "@/lib/i18n";
import { qrPath } from "@/lib/qr";

/** Point a phone at the screen and go on reading there. */
export function PageQrCode({ address, onClose }: { address: string; onClose: () => void }) {
  const { t } = useI18n();
  const qr = useMemo(() => qrPath(address), [address]);
  return (
    <Dialog title={t("pageMenu.qr")} description={t("pageMenu.qrHint")} onClose={onClose}>
      {qr && (
        // White in both themes, with the quiet zone of four modules scanners need.
        <svg
          viewBox={`-4 -4 ${qr.size + 8} ${qr.size + 8}`}
          className="mx-auto block w-full max-w-64 rounded-lg"
          role="img"
          aria-label={address}
        >
          <rect x="-4" y="-4" width={qr.size + 8} height={qr.size + 8} fill="#fff" />
          <path d={qr.d} fill="#000" shapeRendering="crispEdges" />
        </svg>
      )}
      <p className="mt-4 text-center text-sm break-all text-[var(--muted)]">{address}</p>
    </Dialog>
  );
}
