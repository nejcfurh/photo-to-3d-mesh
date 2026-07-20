/** Ambient backdrop: gradient blooms + a triangulated wireframe — the app's own
 *  output (mesh edges and vertices) used as scenery. Purely decorative. */
const TOP_LEFT_VERTS = [
  [40, 60], [210, 30], [150, 190], [330, 120], [60, 300], [280, 290],
  [470, 50], [430, 250], [180, 430], [390, 430], [20, 470],
]
const BOTTOM_RIGHT_VERTS = [
  [1400, 840], [1230, 870], [1330, 700], [1140, 780], [1410, 600],
  [1230, 560], [1050, 860], [1090, 660], [1420, 420],
]

export function Background() {
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      <div className="bg-blooms absolute inset-0" />
      <svg
        className="absolute inset-0 h-full w-full text-accent opacity-[0.15] dark:opacity-[0.22]"
        viewBox="0 0 1440 900"
        preserveAspectRatio="xMidYMid slice"
        fill="none"
        stroke="currentColor"
        strokeWidth="1"
      >
        {/* top-left mesh fragment — sits lower on the canvas */}
        <g transform="translate(0, 90)">
          <g className="mesh-draw">
            <path pathLength={1} d="M40 60 L210 30 L150 190 Z" />
            <path pathLength={1} d="M210 30 L330 120 L150 190 Z" />
            <path pathLength={1} d="M40 60 L60 300 L150 190" />
            <path pathLength={1} d="M330 120 L470 50 L430 250 Z" />
            <path pathLength={1} d="M210 30 L470 50" />
            <path pathLength={1} d="M150 190 L280 290 L330 120" />
            <path pathLength={1} d="M60 300 L280 290 L430 250" />
            <path pathLength={1} d="M60 300 L180 430 L280 290" />
            <path pathLength={1} d="M280 290 L390 430 L430 250" />
            <path pathLength={1} d="M180 430 L390 430" />
            <path pathLength={1} d="M60 300 L20 470 L180 430" />
          </g>
          <g fill="currentColor" stroke="none">
            {TOP_LEFT_VERTS.map(([x, y]) => (
              <circle key={`tl-${x}-${y}`} cx={x} cy={y} r="2.5" />
            ))}
          </g>
        </g>

        {/* bottom-right mesh fragment */}
        <g>
          <g className="mesh-draw" style={{ animationDelay: '0.25s' }}>
            <path pathLength={1} d="M1400 840 L1230 870 L1330 700 Z" />
            <path pathLength={1} d="M1230 870 L1140 780 L1330 700" />
            <path pathLength={1} d="M1330 700 L1410 600 L1230 560" />
            <path pathLength={1} d="M1330 700 L1230 560 L1140 780" />
            <path pathLength={1} d="M1140 780 L1050 860 L1230 870" />
            <path pathLength={1} d="M1140 780 L1090 660 L1230 560" />
            <path pathLength={1} d="M1050 860 L1090 660" />
            <path pathLength={1} d="M1410 600 L1420 420 L1230 560" />
          </g>
          <g fill="currentColor" stroke="none">
            {BOTTOM_RIGHT_VERTS.map(([x, y]) => (
              <circle key={`br-${x}-${y}`} cx={x} cy={y} r="2.5" />
            ))}
          </g>
        </g>
      </svg>
    </div>
  )
}
