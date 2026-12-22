// Original illustrative noodle bowl. All marks are decorative.
export default function Bowl() {
  return (
    <svg aria-hidden viewBox="0 0 560 530" className="bowl">
      <defs>
        <g id="sprig" fill="#619b46" stroke="#203527" strokeWidth="3">
          <path d="M0 0Q-80 -40 -60 -120Q25 -84 0 0" />
          <path d="M0 0Q-4 -87 72 -110Q77 -36 0 0" fill="#afd255" />
          <path
            d="M0 0L-46 -95M-25 -51L-46 -60M0 0L56 -87M26 -40L50 -48"
            fill="none"
          />
        </g>
        <path id="star" d="M0 -26Q2 -3 22 0Q2 3 0 26Q-2 3 -22 0Q-2 -3 0 -26" />
        <path
          id="noodle"
          d="M0 0c20 -53 61 -26 87 -40s22 -41 68 -32s103 87 149 13"
          fill="none"
          strokeLinecap="round"
        />
      </defs>
      <circle cx="280" cy="263" r="224" fill="#ffdda9" />
      <g fill="#ce471a">
        <use href="#star" transform="translate(76 131)" />
        <use href="#star" transform="translate(117 98) scale(.5)" />
        <use href="#star" transform="translate(483 385) scale(.8)" />
      </g>
      <ellipse cx="275" cy="454" rx="180" ry="14" fill="#dcaa71" />
      <g
        stroke="#262721"
        strokeWidth="4"
        strokeLinejoin="round"
        strokeLinecap="round"
      >
        <path
          d="M280 281L456 18L469 26L293 285M322 291L529 83L541 95L332 300"
          fill="#733728"
        />
        <path
          d="M436 46l13 9m-21 3l12 9m61 45l12 11m-22 -1l12 11"
          stroke="#ffd773"
        />
        <path d="M212 420v25q66 19 132 0v-25" fill="#fffbf1" />
        <ellipse cx="276" cy="278" rx="212" ry="74" fill="#fffcf2" />
        <ellipse cx="276" cy="282" rx="194" ry="57" fill="#ab3816" />
        <use href="#sprig" transform="translate(162 276) rotate(-22)" />
        <use
          href="#sprig"
          transform="translate(359 297) rotate(38) scale(1.12)"
        />
        <g strokeWidth="15">
          {Array.from({ length: 7 }, (_, i) => (
            <g key={i} transform={`translate(${119 + i * 3} ${266 + i * 11})`}>
              <use href="#noodle" />
              <use href="#noodle" stroke="#ffc44f" strokeWidth="10" />
            </g>
          ))}
        </g>
        <g transform="rotate(-28 225 244)">
          <rect
            x="158"
            y="165"
            width="130"
            height="154"
            rx="65"
            fill="#fff9da"
          />
          <circle cx="222" cy="244" r="40" fill="#ff921b" />
          <path
            d="M198 234q6 -15 20 -15"
            stroke="white"
            strokeWidth="7"
            fill="none"
          />
        </g>
        <g fill="#aecc57">
          {[
            [319, 179],
            [346, 207],
            [133, 236],
            [390, 275],
            [298, 258],
            [322, 277],
            [119, 264],
          ].map(([x, y]) => (
            <ellipse
              key={x}
              cx={x}
              cy={y}
              rx="12"
              ry="7"
              transform={`rotate(-35 ${x} ${y})`}
            />
          ))}
        </g>
        <path
          d="M64 278C91 371 453 380 488 278Q460 442 276 442Q96 442 64 278"
          fill="#ef642c"
        />
        <path
          d="M84 320C152 393 411 398 468 320"
          stroke="#ffca8a"
          fill="none"
          strokeWidth="7"
        />
        <g fill="#ffefbc" stroke="none">
          {[156, 215, 276, 337, 396].map((x, i) => (
            <use
              key={x}
              href="#star"
              transform={`translate(${x} ${403 - 7 * (2 - i) ** 2}) scale(.64)`}
            />
          ))}
        </g>
        <path
          d="M194 132c31 -27 -29 -46 4 -79M253 129c33 -33 -36 -66 5 -104M309 135c31 -27 -29 -46 4 -79"
          stroke="#943d19"
          strokeWidth="7"
          fill="none"
        />
      </g>
    </svg>
  );
}
