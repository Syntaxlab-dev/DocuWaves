import { useEffect, useRef, type HTMLAttributes } from "react";

/** One line of a details or FAQ group. An address that ends in its id opens
 *  it, on arrival and while the page is open. */
export function Fold({ id, children, ...props }: HTMLAttributes<HTMLDetailsElement>) {
  const ref = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    function openIfMeant() {
      let wanted = window.location.hash.slice(1);
      try {
        wanted = decodeURIComponent(wanted);
      } catch {
        // A stray % in the address: compared as it is.
      }
      if (!id || wanted !== id || !ref.current) return;
      ref.current.open = true;
      ref.current.scrollIntoView({ block: "start" });
    }
    openIfMeant();
    window.addEventListener("hashchange", openIfMeant);
    return () => window.removeEventListener("hashchange", openIfMeant);
  }, [id]);
  return (
    <details {...props} id={id} ref={ref}>
      {children}
    </details>
  );
}
