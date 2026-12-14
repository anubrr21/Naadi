import type { Metadata, Viewport } from "next";
import { JetBrains_Mono, Sora, Tiro_Devanagari_Hindi } from "next/font/google";
import "./globals.css";

const sora = Sora({ variable: "--font-sans", subsets: ["latin"] });
const mono = JetBrains_Mono({ variable: "--font-mono", subsets: ["latin"] });
const devanagari = Tiro_Devanagari_Hindi({
  variable: "--font-deva",
  subsets: ["devanagari"],
  weight: "400",
});

export const metadata: Metadata = {
  title: "NAADI · नाड़ी",
  description: "Let a living organism redesign India.",
};

export const viewport: Viewport = {
  themeColor: "#070B18",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${sora.variable} ${mono.variable} ${devanagari.variable}`}>
      <body>{children}</body>
    </html>
  );
}
