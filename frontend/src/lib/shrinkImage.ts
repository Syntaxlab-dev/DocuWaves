/** The longest side an uploaded picture keeps: twice the width of the text
 *  column on a sharp screen, and still enough to zoom into. */
const MAX_EDGE = 2560;
const TYPES = ["image/jpeg", "image/png", "image/webp"];

/** The size to draw at, or null when the picture is small enough already. */
export function shrunkSize(width: number, height: number): { width: number; height: number } | null {
  const factor = MAX_EDGE / Math.max(width, height);
  return factor < 1 ? { width: Math.round(width * factor), height: Math.round(height * factor) } : null;
}

/**
 * A photo straight from a phone is 4000 pixels and 5 MB, of which a page
 * shows a quarter. Scaled down here, before the upload, so the large file
 * never travels and never lands in the repository, where it would stay for
 * good. Anything that goes wrong uploads the file as it is.
 */
export async function shrinkImage(file: File): Promise<File> {
  if (!TYPES.includes(file.type) || typeof createImageBitmap !== "function") return file;
  try {
    const picture = await createImageBitmap(file);
    const size = shrunkSize(picture.width, picture.height);
    if (!size) return file;
    const canvas = document.createElement("canvas");
    canvas.width = size.width;
    canvas.height = size.height;
    const context = canvas.getContext("2d");
    if (!context) return file;
    context.imageSmoothingQuality = "high";
    context.drawImage(picture, 0, 0, size.width, size.height);
    picture.close();
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, file.type, 0.88));
    // A screenshot of few colours can come out larger than it went in, and a
    // browser that cannot write this type answers with a PNG.
    return blob && blob.type === file.type && blob.size < file.size ? new File([blob], file.name, { type: file.type }) : file;
  } catch {
    return file;
  }
}
