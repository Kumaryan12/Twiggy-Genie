import Link from "next/link";
import { Soup, Sparkle } from "lucide-react";
export function Mark() {
  return (
    <span className="mark" aria-hidden>
      <Soup size={28} />
      <Sparkle size={13} fill="currentColor" />
    </span>
  );
}
export function Brand() {
  return (
    <Link className="brand" href="/">
      <Mark />
      Twiggy Genie
    </Link>
  );
}
export function Header() {
  return (
    <header className="top">
      <Brand />
      <nav>
        <Link href="/developers">Developers</Link>
        <Link className="btn outline" href="/login">
          Log in
        </Link>
      </nav>
    </header>
  );
}
