import type { Metadata } from "next";
import "./pretell-light.css";

export const metadata: Metadata = {
  title: "Pretell — Global AI Trading Terminal",
  description:
    "Independent ₹0-budget global & NSE/BSE AI trading intelligence platform with paper-first safety, risk engine, and real market data.",
  manifest: "/manifest.webmanifest",
  icons: {
    icon: [
      { url: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { url: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
    ],
    apple: "/icons/apple-touch-icon.png",
  },
  appleWebApp: {
    capable: true,
    statusBarStyle: "default",
    title: "Pretell",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="light" style={{ colorScheme: "only light" }} suppressHydrationWarning>
      <head>
        <meta name="color-scheme" content="only light" />
        <meta name="theme-color" content="#059669" />
        <meta name="darkreader-lock" />
        <style>{`:root,html,html.light,body{color-scheme:only light;background-color:#f8fafc;color:#0f172a;--background:#f8fafc;--foreground:#0f172a;--card:#ffffff;--card-foreground:#0f172a;--surface-alt:#f1f5f9;--border:#e2e8f0;--muted:#f1f5f9;--muted-foreground:#475569;}`}</style>
        <script
          dangerouslySetInnerHTML={{
            __html: `(function(){try{var r=document.documentElement;r.classList.remove('dark');r.classList.add('light');r.style.colorScheme='only light';}catch(e){}})();`,
          }}
        />
      </head>
      <body
        className="min-h-screen bg-[#f8fafc] text-[#0f172a] antialiased"
        style={{ backgroundColor: "#f8fafc", color: "#0f172a" }}
      >
        {children}
      </body>
    </html>
  );
}
