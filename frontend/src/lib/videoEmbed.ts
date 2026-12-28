/**
 * The player address for a video page, or null for anything else.
 *
 * YouTube, Vimeo and PeerTube. PeerTube runs on anybody's host, so it is
 * recognised by the shape of its addresses; never on this site's own host,
 * where such a path would be a page of the documentation in a frame.
 */
export type VideoEmbed = { src: string; host: string };

const ID = /^[\w-]{6,64}$/;

function seconds(value: string | null): number {
  const match = /^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?$/.exec(value ?? "");
  return match ? Number(match[1] ?? 0) * 3600 + Number(match[2] ?? 0) * 60 + Number(match[3] ?? 0) : 0;
}

export function videoEmbed(address: string, ownHost = window.location.host): VideoEmbed | null {
  let url: URL;
  try {
    url = new URL(address);
  } catch {
    return null;
  }
  if (url.protocol !== "https:" || url.host === ownHost) return null;
  const host = url.hostname.replace(/^(www|m)\./, "");
  const parts = url.pathname.split("/").filter(Boolean);
  const start = seconds(url.searchParams.get("t") ?? url.searchParams.get("start"));

  if (host === "youtube.com" || host === "youtube-nocookie.com" || host === "youtu.be") {
    const id =
      host === "youtu.be" ? parts[0]
      : ["embed", "shorts", "live"].includes(parts[0]) ? parts[1]
      : url.searchParams.get("v");
    if (!id || !ID.test(id)) return null;
    return {
      src: `https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0${start ? `&start=${start}` : ""}`,
      host: "YouTube",
    };
  }
  if (host === "vimeo.com" || host === "player.vimeo.com") {
    const at = parts.findIndex((part) => /^\d+$/.test(part));
    if (at === -1) return null;
    // An unlisted video carries a second part, without which it won't play.
    const secret = url.searchParams.get("h") ?? parts[at + 1];
    const h = secret && /^[0-9a-f]+$/.test(secret) ? `&h=${secret}` : "";
    return { src: `https://player.vimeo.com/video/${parts[at]}?autoplay=1&dnt=1${h}`, host: "Vimeo" };
  }
  const id = parts[0] === "w" ? parts[1] : parts[0] === "videos" && ["watch", "embed"].includes(parts[1]) ? parts[2] : "";
  if (!id || !ID.test(id)) return null;
  return { src: `https://${url.host}/videos/embed/${id}?autoplay=1${start ? `&start=${start}` : ""}`, host: url.host };
}
