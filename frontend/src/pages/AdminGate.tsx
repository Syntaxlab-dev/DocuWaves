import { lazy, Suspense, useState } from "react";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { firstRunStep, setFirstRunStep } from "@/lib/firstRun";
import { Login } from "@/pages/Login";
import { ReaderNotice } from "@/pages/ReaderNotice";

// The admin area is most of the app's code, and a reader never opens it: it
// is its own chunk, fetched the first time somebody signs in.
const AdminApp = lazy(() => import("@/pages/AdminApp").then((m) => ({ default: m.AdminApp })));

// Seen once in the life of an instance, so not in anybody else's download.
const FirstRun = lazy(() => import("@/pages/FirstRun").then((m) => ({ default: m.FirstRun })));

export function AdminGate() {
  const { status, loading } = useAuth();
  const { t } = useI18n();
  // The first run goes on for two more steps after the account exists (and
  // through a reload in between).
  const [guiding, setGuiding] = useState(() => firstRunStep() !== null);

  if (loading || status === null) return <div className="p-8 text-[var(--muted)]">{t("common.loading")}</div>;
  if (status.setup_required || (guiding && status.role === "admin")) {
    return (
      <Suspense fallback={<div className="p-8 text-[var(--muted)]">{t("common.loading")}</div>}>
        <FirstRun
          tokenRequired={Boolean(status.setup_token_required)}
          accountExists={!status.setup_required}
          onAccount={() => setGuiding(true)}
          onDone={() => {
            setFirstRunStep(null);
            setGuiding(false);
          }}
        />
      </Suspense>
    );
  }
  if (!status.authenticated) return <Login />;
  // A reader account reads private projects on the docs site; the admin API
  // refuses it outright, so it gets an explanation instead of a broken UI.
  if (status.role === "reader") return <ReaderNotice username={status.username ?? ""} />;
  return (
    <Suspense fallback={<div className="p-8 text-[var(--muted)]">{t("common.loading")}</div>}>
      <AdminApp />
    </Suspense>
  );
}
