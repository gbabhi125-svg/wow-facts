import type { Metadata, Viewport } from "next";
import { Fredoka, Nunito } from "next/font/google";
import "./globals.css";

const display = Fredoka({ subsets: ["latin"], weight: ["500", "600", "700"], variable: "--font-display" });
const body = Nunito({ subsets: ["latin"], weight: ["500", "700", "800"], variable: "--font-body" });

export const metadata: Metadata = {
  title: "Wow Facts",
  description: "Amazing true facts for curious kids aged 6 to 12, each one checked against its source.",
};
export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#EAF7FF" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${display.variable} ${body.variable}`}>
      <body>{children}</body>
    </html>
  );
}
