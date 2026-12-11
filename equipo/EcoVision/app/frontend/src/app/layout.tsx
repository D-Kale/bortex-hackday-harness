import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "EcoVision (SortData) — Estación Inteligente de Residuos",
  description:
    "Clasificación asistida Edge AI 100% local y analítica de sostenibilidad para Hackday BorTex 2026.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="es" className="h-full antialiased">
      <body className="min-h-full flex flex-col bg-[#F2F6FA] text-slate-900">
        {children}
      </body>
    </html>
  );
}
