import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "triage-dvwa",
  description: "Remediación de vulnerabilidades con agentes — DVWA",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es">
      <body>
        <div className="topbar">
          <span className="brand">🛡️ triage-dvwa</span>
          <span className="muted small">detectar · priorizar · remediar · proponer</span>
          <span className="spacer" />
          <a className="small" href="/">corridas</a>
        </div>
        {children}
      </body>
    </html>
  );
}
