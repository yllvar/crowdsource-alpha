import type { Metadata } from "next";
import { Inter, Outfit } from "next/font/google";
import "./globals.css";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
});

const outfit = Outfit({
  variable: "--font-outfit",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "CrowdQuant | Alpha Generation Platform",
  description: "High-throughput crowdsourced ML signals for quantitative trading.",
  keywords: ["quantitative trading", "alpha", "crowdsourcing", "machine learning", "finance"],
  openGraph: {
    title: "CrowdQuant | Alpha Generation Platform",
    description: "High-throughput crowdsourced ML signals for quantitative trading.",
    type: "website",
    locale: "en_US",
    siteName: "CrowdQuant",
  },
  twitter: {
    card: "summary_large_image",
    title: "CrowdQuant | High-Throughput Alpha",
    description: "Crowdsourced ML forecast signals, scored and calibrated for edge.",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className={`${inter.variable} ${outfit.variable}`}>
        {/* Backdrop Glow Effects */}
        <div className="bg-glow bg-glow-1" />
        <div className="bg-glow bg-glow-2" />
        
        <header className="main-header glass">
          <div className="container header-content">
            <div className="logo">
              <span className="text-gradient">CrowdQuant</span>
            </div>
            <nav className="nav">
              <a href="/">Dashboard</a>
              <a href="/leaderboard">Leaderboard</a>
              <a href="/history">Your Submissions</a>
            </nav>
            <div className="auth-status">
              <button className="btn btn-secondary">Connect Wallet</button>
            </div>
          </div>
        </header>

        <main className="main-layout">
          {children}
        </main>

        <footer className="footer section-padding border-top">
          <div className="container footer-content">
            <div className="footer-brand">
              <div className="logo-small text-gradient">CQ</div>
              <p className="text-muted">Crowdsourced Edge. Calibrated Signals.</p>
            </div>
            <div className="footer-links">
              <span>© 2026 CrowdQuant. All rights reserved.</span>
              <a href="/docs">Documentation</a>
              <a href="/status">System Status</a>
            </div>
          </div>
        </footer>

      </body>
    </html>
  );
}
