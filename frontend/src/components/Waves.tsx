/** The waves from the logo as the lower edge of a dark area: two bands in
 *  the accent colour, and a third in the colour of whatever follows, so the
 *  area ends in a waterline instead of a straight cut. Decoration only. */
export function Waves({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 1440 160" preserveAspectRatio="none" aria-hidden="true" className={`waves ${className}`}>
      <path className="waves-back" d="M0 78c150-44 300-52 470-18s300 62 480 36 330-74 490-52v116H0Z" />
      <path className="waves-mid" d="M0 104c170 34 330 30 500-4s330-60 520-26 290 46 420 20v66H0Z" />
      <path className="waves-front" d="M0 132c160-26 330-30 520-6s360 28 540 4 270-26 380-10v40H0Z" />
    </svg>
  );
}
