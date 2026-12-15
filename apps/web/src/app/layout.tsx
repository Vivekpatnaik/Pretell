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
    <html lang="en" className="dark" style={{ colorScheme: "dark" }} suppressHydrationWarning>
      <head>
        <meta name="color-scheme" content="dark light" />
        <meta name="theme-color" content="#11161f" />
        <meta name="darkreader-lock" />
        <style>{`:root,html.dark,body{color-scheme:dark;background-color:#11161f;color:#e6edf5;--background:#11161f;--foreground:#e6edf5;--card:#1a212e;--card-foreground:#e6edf5;--surface-alt:#161c27;--border:#2e3a4f;--muted:#222b3b;--muted-foreground:#9fb0c7;}html.light,html.light body{color-scheme:only light;background-color:#f8fafc;color:#0f172a;--background:#f8fafc;--foreground:#0f172a;--card:#ffffff;--card-foreground:#0f172a;--surface-alt:#f1f5f9;--border:#e2e8f0;--muted:#f1f5f9;--muted-foreground:#475569;}`}</style>
        <script
          dangerouslySetInnerHTML={{
            __html: `(function(){try{var saved=localStorage.getItem('pretell_theme');var mode=(saved==='light'||saved==='dark')?saved:'dark';var r=document.documentElement;r.classList.remove('light','dark');r.classList.add(mode);r.style.colorScheme=mode==='dark'?'dark':'only light';}catch(e){}})();`,
          }}
        />
      </head>
      <body className="min-h-screen bg-[var(--background)] text-[var(--foreground)] antialiased">
        {children}
      </body>
    </html>
  );
}
