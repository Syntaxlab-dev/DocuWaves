import { useState, type ReactNode } from "react";
import { Play } from "lucide-react";
import { useI18n } from "@/lib/i18n";
import { videoEmbed } from "@/lib/videoEmbed";

/**
 * A video from another site (`<!-- video -->`). Nothing is loaded from there
 * until the reader presses play -- not even a preview picture, which would
 * already tell the other site who reads this page.
 */
export function Video({ url, title, children }: { url: string; title: string; children: ReactNode }) {
  const { t } = useI18n();
  const [playing, setPlaying] = useState(false);
  const embed = videoEmbed(url);
  // Not a site we know a player for: the link it was written as.
  if (!embed) return <>{children}</>;
  return (
    <div className="video">
      {playing ? (
        <iframe
          src={embed.src}
          title={title || embed.host}
          allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
          allowFullScreen
          referrerPolicy="strict-origin-when-cross-origin"
        />
      ) : (
        <button type="button" onClick={() => setPlaying(true)}>
          <Play className="video-play" aria-hidden="true" />
          <strong>{title || t("blocks.videoPlay")}</strong>
          <span>{t("blocks.videoHint").replace("{host}", embed.host)}</span>
        </button>
      )}
      {/* On paper, where nothing plays. */}
      <p className="video-print">{children}</p>
    </div>
  );
}
