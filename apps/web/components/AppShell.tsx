"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, getToken, setToken, type Me } from "@/lib/api";

export default function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const [me, setMe] = useState<Me | null>(null);

  useEffect(() => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    api.get<Me>("/auth/me").then(setMe).catch(() => router.replace("/login"));
  }, [router]);

  if (!me) return <div className="center-page muted">Loading…</div>;

  const nav = [
    { href: "/review", label: "Review queue" },
    { href: "/clients", label: "Clients" },
  ];

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">Kuwenta</div>
        {nav.map((n) => (
          <Link key={n.href} href={n.href} className={path.startsWith(n.href) ? "active" : ""}>
            {n.label}
          </Link>
        ))}
        <div className="spacer" />
        <div className="who">
          {me.full_name}
          <br />
          {me.firm_name}
        </div>
        <a
          href="/login"
          onClick={(e) => {
            e.preventDefault();
            setToken(null);
            router.replace("/login");
          }}
        >
          Sign out
        </a>
      </aside>
      <main className="main">{children}</main>
    </div>
  );
}
