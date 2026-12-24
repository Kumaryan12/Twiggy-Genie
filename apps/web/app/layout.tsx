import "@fontsource-variable/geist";
import "@fontsource-variable/fraunces/wght.css";
import "@fontsource-variable/fraunces/wght-italic.css";
import "./globals.css";

export const metadata = {
  title: "Twiggy Genie",
  description:
    "Discover food and review simulated orders with your own food assistant.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
