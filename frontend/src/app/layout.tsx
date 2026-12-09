import type { Metadata } from "next";
import Link from "next/link";
import { Navbar } from "@/components/Navbar";
import { ThemeProvider } from "@/components/ThemeProvider";
import "./globals.css";

export const metadata: Metadata = {
  title: "UK Migration & Housing Atlas",
  description:
    "Authoritative, citation-backed UK public statistics covering asylum support, small boat arrivals, licensed HMOs, local crime, and fiscal accounts.",
};

const THEME_INIT_SCRIPT = `(function(){try{var t=localStorage.getItem('atlas-theme');if(t==='light'){document.documentElement.classList.remove('dark');}else{document.documentElement.classList.add('dark');}}catch(e){}})();`;

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en-GB" className="dark" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="min-h-screen flex flex-col bg-[#f8fafc] text-[#0f172a] dark:bg-[#0b1120] dark:text-[#f8fafc] antialiased transition-colors duration-150">
        <ThemeProvider>
          <Navbar />
          <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-8 sm:px-6 lg:px-8">
            {children}
          </main>
          <footer className="border-t border-slate-200 bg-white dark:border-slate-800 dark:bg-[#111827]">
            <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-6 text-xs text-slate-500 dark:text-slate-400 sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
              <p>
                UK Migration &amp; Housing Atlas · All figures sourced strictly
                from official UK government statistical releases (Home Office,
                ONS, Police.uk, MHCLG, FCDO, NHS Digital).
              </p>
              <div className="flex items-center gap-4 shrink-0">
                <Link
                  href="/methodology"
                  className="font-medium text-slate-700 hover:text-blue-700 dark:text-slate-300 dark:hover:text-blue-400"
                >
                  Methodology &amp; Data Gaps
                </Link>
                <Link
                  href="/councils"
                  className="font-medium text-slate-700 hover:text-blue-700 dark:text-slate-300 dark:hover:text-blue-400"
                >
                  Council Directory
                </Link>
              </div>
            </div>
          </footer>
        </ThemeProvider>
      </body>
    </html>
  );
}
