import "./globals.css";

export const metadata = {
  title: "Twiggy Genie",
  description: "A conversational food ordering assistant in development.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body>{children}</body></html>;
}
