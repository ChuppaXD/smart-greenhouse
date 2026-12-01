
import { useEffect, useState } from "react";
import { Link, Outlet } from "react-router-dom";

import HealthStatus from "./HealthStatus";

import {
  subscribeRealtimeStatus,
  type RealtimeStatus,
} from "../services/realtime";

export default function AppLayout() {
  const [socketStatus, setSocketStatus] =
    useState<RealtimeStatus>("connecting");

  useEffect(() => {
    const unsubscribe = subscribeRealtimeStatus(
      setSocketStatus
    );

    return unsubscribe;
  }, []);

  const socketLabel =
    socketStatus === "connected"
      ? "Live: connected"
      : socketStatus === "connecting"
        ? "Live: connecting"
        : "Live: down";

  const socketStyle =
    socketStatus === "connected"
      ? "bg-emerald-100 text-emerald-800"
      : socketStatus === "connecting"
        ? "bg-amber-100 text-amber-800"
        : "bg-red-100 text-red-800";

  return (
    <div className="min-h-screen">
      <header className="border-b bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-6 py-4">
          <div>
            <h1 className="text-xl font-bold text-slate-900">
              Smart Greenhouse
            </h1>
          </div>

          <div className="flex flex-wrap items-center gap-4">
            <nav className="flex gap-4">
              <Link
                to="/"
                className="text-slate-600 hover:text-slate-900"
              >
                Home
              </Link>

              <Link
                to="/dashboard"
                className="text-slate-600 hover:text-slate-900"
              >
                Dashboard
              </Link>
            </nav>

            <HealthStatus />

            <span
              className={`rounded-full px-3 py-1 text-xs font-semibold ${socketStyle}`}
            >
              {socketLabel}
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-8">
        <Outlet />
      </main>
    </div>
  );
}
