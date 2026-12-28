/** Where the first run is after the account was created, for this browser
 *  tab only: a reload carries on, any other visit goes to the admin area. */
const KEY = "docuwaves-first-run";

export type FirstRunStep = "look" | "start";

export function firstRunStep(): FirstRunStep | null {
  try {
    const stored = window.sessionStorage.getItem(KEY);
    return stored === "look" || stored === "start" ? stored : null;
  } catch {
    return null;
  }
}

export function setFirstRunStep(step: FirstRunStep | null): void {
  try {
    if (step) window.sessionStorage.setItem(KEY, step);
    else window.sessionStorage.removeItem(KEY);
  } catch {
    // Not remembered across a reload; the steps still follow each other.
  }
}

/** The setup code out of the installer's link, /admin#setup=<code>. It is in
 *  the fragment because a browser does not send that part to any server. */
export function setupCodeFromHash(hash: string): string {
  const match = /^#setup=([A-Za-z0-9._~-]+)$/.exec(hash);
  return match ? match[1] : "";
}
