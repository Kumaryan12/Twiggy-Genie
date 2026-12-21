import Status from "./status";

function Bowl() {
  return (
    <svg viewBox="0 0 500 460" aria-hidden="true" className="mx-auto w-full max-w-lg">
      <circle cx="250" cy="226" r="207" fill="#ffd576" />
      <ellipse cx="250" cy="405" rx="153" ry="17" fill="#23392b" />
      <g stroke="#23392b" strokeWidth="7" strokeLinejoin="round" strokeLinecap="round">
        <path d="M320 236L407 37L421 45L331 236 M357 238L470 79L483 89L370 245" fill="#f45b31"/>
        <path d="M175 380V401Q250 424 325 401V380" fill="#fff8e9"/>
        <ellipse cx="250" cy="246" rx="202" ry="66" fill="#fff8e9"/>
        <ellipse cx="250" cy="252" rx="180" ry="51" fill="#e74922"/>
        <path d="M174 275Q71 232 103 139Q196 153 174 275 M321 276Q335 172 406 170Q421 251 321 276" fill="#72a35a"/>
        <path d="M122 176L164 245M383 199L344 251" fill="none"/>
        <path d="M148 270C108 201 224 125 276 175S385 208 333 275Z" fill="#fff8e9"/>
        <circle cx="237" cy="230" r="43" fill="#ffb314"/>
        <path d="M48 246Q250 339 452 246Q420 403 250 401Q80 403 48 246Z" fill="#f45b31"/>
        <path d="M68 295Q250 371 432 295" stroke="#fff8e9" fill="none"/>
        <path d="M203 126C235 94 173 86 208 49M258 131C290 99 228 91 263 54" fill="none"/>
      </g>
      <path fill="#23392b" d="M65 67Q67 103 102 106Q67 108 65 145Q60 108 27 106Q60 103 65 67M324 72Q326 96 349 98Q326 100 324 124Q320 100 299 98Q320 96 324 72"/>
    </svg>
  );
}

export default function Home() {
  return (
    <main className="mx-auto flex min-h-svh max-w-[1440px] flex-col px-[6vw]">
      <header className="flex items-center justify-between border-b border-current/25 py-7">
        <strong className="text-xl tracking-tight sm:text-2xl">✦ Twiggy Genie</strong>
        <Status />
      </header>
      <section className="grid flex-1 items-center gap-6 py-12 md:grid-cols-[1.15fr_1fr]">
        <div>
          <p className="mb-6 text-xs font-bold tracking-[.2em] uppercase">Coming soon</p>
          <h1>What are you<br/><em className="text-[#c6401a]">craving?</em></h1>
          <p className="mt-7 max-w-md text-lg leading-relaxed">
            Tell Genie what sounds good, what to avoid and how much to spend.
            You’ll get to review every order before it’s placed.
          </p>
        </div>
        <Bowl />
      </section>
      <footer className="border-t border-current/25 py-6 text-sm">Development preview · Ordering is unavailable</footer>
    </main>
  );
}
