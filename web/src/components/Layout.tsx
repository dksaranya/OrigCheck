import { NavLink } from "react-router-dom";
import { LayoutDashboard, Search, Shield } from "lucide-react";

export function Layout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-surface-900 text-slate-100">
      <div className="pointer-events-none fixed inset-0 overflow-hidden">
        <div className="absolute -top-40 -right-40 h-96 w-96 rounded-full bg-brand-600/20 blur-3xl" />
        <div className="absolute top-1/2 -left-40 h-80 w-80 rounded-full bg-brand-500/10 blur-3xl" />
      </div>

      <header className="relative z-10 border-b border-white/5 bg-surface-900/80 backdrop-blur-xl">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-4 sm:px-6">
          <NavLink to="/" className="flex items-center gap-3 group">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 shadow-glow">
              <Shield className="h-5 w-5 text-white" />
            </div>
            <div>
              <div className="font-display text-xl font-bold tracking-tight text-white group-hover:text-brand-300 transition">
                OrigCheck
              </div>
              <div className="text-xs text-slate-500">Shop with confidence</div>
            </div>
          </NavLink>

          <nav className="flex items-center gap-1">
            <NavLink
              to="/"
              className={({ isActive }) =>
                `flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition ${
                  isActive ? "bg-brand-600/20 text-brand-300" : "text-slate-400 hover:text-white hover:bg-white/5"
                }`
              }
            >
              <Search className="h-4 w-4" />
              Search
            </NavLink>
            <NavLink
              to="/brands"
              className={({ isActive }) =>
                `flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition ${
                  isActive ? "bg-brand-600/20 text-brand-300" : "text-slate-400 hover:text-white hover:bg-white/5"
                }`
              }
            >
              <LayoutDashboard className="h-4 w-4" />
              Brands
            </NavLink>
          </nav>
        </div>
      </header>

      <main className="relative z-10 mx-auto max-w-7xl px-4 py-8 sm:px-6">{children}</main>

      <footer className="relative z-10 border-t border-white/5 py-8 text-center text-sm text-slate-500">
        OrigCheck helps you shop safely — always verify packaging before you buy.
      </footer>
    </div>
  );
}
