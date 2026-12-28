import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { Check, Compass, Download, Eye, EyeOff, FolderPlus, LogIn } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { UiLanguageToggle } from "@/components/UiLanguageToggle";
import { api, ApiError, type OidcStatus } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { firstRunStep, setFirstRunStep, setupCodeFromHash, type FirstRunStep } from "@/lib/firstRun";
import { useI18n } from "@/lib/i18n";
import { PDF_DEFAULTS } from "@/lib/printBranding";
import { markForSite, useSite } from "@/lib/site";
import { applyAccent, DEFAULT_ACCENT } from "@/lib/theme";
import { APPEARANCE_DEFAULTS, THEMES } from "@/pages/admin/BrandingCard";
import { contentPath } from "@/pages/admin/contentPath";

const STEPS = ["account", "look", "start"] as const;
const STEP_LABELS = { account: "setup.stepAccount", look: "setup.stepLook", start: "setup.stepStart" } as const;

/**
 * The first run of an instance, step by step: the administrator account,
 * then what the site is called and looks like, then where to start. It
 * carries on from the installer's wizard (backend/app/setup_wizard), whose
 * link brings the setup code along.
 *
 * Only the account is required. The other two steps write through the same
 * endpoints as the admin area, so everything can be changed there later and
 * skipping them leaves nothing half done.
 */
export function FirstRun({
  tokenRequired,
  accountExists,
  onAccount,
  onDone,
}: {
  tokenRequired: boolean;
  accountExists: boolean;
  onAccount: () => void;
  onDone: () => void;
}) {
  const { t, lang, setLang } = useI18n();
  const { site } = useSite();
  const navigate = useNavigate();
  const [step, setStep] = useState<FirstRunStep>(() => firstRunStep() ?? "look");
  const current = accountExists ? step : "account";

  function finish(path: string) {
    onDone();
    navigate(path, { replace: true });
  }

  function toStart() {
    setFirstRunStep("start");
    setStep("start");
  }

  return (
    <main className="auth-screen flex min-h-screen flex-col items-center justify-center gap-6 px-4 py-10">
      <div className="flex items-center gap-3">
        <img src={markForSite(site)} alt="" className="h-10 w-10 object-contain" />
        <div className="text-xl font-semibold tracking-tight">{site.name}</div>
      </div>
      <Progress current={current} />
      <Card className="w-full max-w-lg shadow-xl">
        {current === "account" && <AccountStep tokenRequired={tokenRequired} onCreated={onAccount} />}
        {current === "look" && <LookStep onNext={toStart} />}
        {current === "start" && <StartStep onDone={finish} />}
      </Card>
      <UiLanguageToggle lang={lang} onChange={setLang} />
      <span className="sr-only" role="status">
        {t("setup.progress")
          .replace("{n}", String(STEPS.indexOf(current) + 1))
          .replace("{total}", String(STEPS.length))}
      </span>
    </main>
  );
}

function Progress({ current }: { current: (typeof STEPS)[number] }) {
  const { t } = useI18n();
  const position = STEPS.indexOf(current);
  return (
    <ol className="flex items-center gap-2 text-sm">
      {STEPS.map((step, i) => (
        <li
          key={step}
          aria-current={i === position ? "step" : undefined}
          className={`flex items-center gap-2 ${i === position ? "font-semibold" : "text-[var(--muted)]"}`}
        >
          {i > 0 && <span aria-hidden="true" className="h-px w-6 bg-[var(--border)]" />}
          <span
            aria-hidden="true"
            className={`flex h-6 w-6 items-center justify-center rounded-full text-xs font-semibold ${
              i <= position ? "bg-[var(--accent)] text-[var(--accent-ink)]" : "border border-[var(--border)]"
            }`}
          >
            {i < position ? <Check className="h-3.5 w-3.5" /> : i + 1}
          </span>
          {t(STEP_LABELS[step])}
        </li>
      ))}
    </ol>
  );
}

function StepHeader({ title, subtitle }: { title: string; subtitle: string }) {
  return (
    <CardHeader>
      <h1 className="text-lg font-semibold">{title}</h1>
      <p className="text-sm text-[var(--muted)]">{subtitle}</p>
    </CardHeader>
  );
}

function Field({ id, label, hint, children }: { id: string; label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      {children}
      {hint && (
        <p id={`${id}-hint`} className="text-xs text-[var(--muted)]">
          {hint}
        </p>
      )}
    </div>
  );
}

function AccountStep({ tokenRequired, onCreated }: { tokenRequired: boolean; onCreated: () => void }) {
  const { t } = useI18n();
  const { refresh } = useAuth();
  const [linkCode] = useState(() => setupCodeFromHash(window.location.hash));
  const [token, setToken] = useState(linkCode);
  // Asked for only when the link did not bring it, or brought a wrong one.
  const [askToken, setAskToken] = useState(tokenRequired && !linkCode);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [oidc, setOidc] = useState<OidcStatus | null>(null);

  useEffect(() => {
    api.oidcStatus().then(setOidc).catch(() => setOidc(null));
    // An SSO sign-in that needs the code first comes back here to say so.
    const params = new URLSearchParams(window.location.search);
    const result = params.get("oidc_login");
    if (result) {
      toast.error(result === "setup_token" ? t("login.oidcSetupToken") : t("login.oidcFailed"));
      window.history.replaceState({}, "", `/admin${window.location.hash}`);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      await api.setup(username, password, token);
    } catch (err) {
      const wrongToken = err instanceof ApiError && err.message === "setup_token_invalid";
      if (wrongToken) setAskToken(true);
      toast.error(wrongToken ? t("setup.tokenInvalid") : err instanceof ApiError ? err.message : t("login.failed"));
      setBusy(false);
      return;
    }
    // The code is spent; it need not stay in the address bar.
    window.history.replaceState(window.history.state, "", window.location.pathname);
    setFirstRunStep("look");
    onCreated();
    await refresh();
  }

  return (
    <>
      <StepHeader title={t("setup.title")} subtitle={t("setup.subtitle")} />
      <CardContent>
        <form onSubmit={onSubmit} className="flex flex-col gap-4">
          {askToken && (
            <Field id="setup-token" label={t("setup.token")} hint={t("setup.tokenHint")}>
              <Input
                id="setup-token"
                aria-describedby="setup-token-hint"
                value={token}
                onChange={(e) => setToken(e.target.value)}
                autoComplete="off"
                spellCheck={false}
                required
                autoFocus
              />
            </Field>
          )}
          <Field id="username" label={t("setup.username")}>
            <Input
              id="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              required
              autoFocus={!askToken}
            />
          </Field>
          <Field id="password" label={t("setup.password")} hint={t("setup.passwordHint")}>
            <div className="flex gap-2">
              <Input
                id="password"
                aria-describedby="password-hint"
                type={visible ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="new-password"
                minLength={8}
                required
              />
              <Button
                type="button"
                variant="outline"
                size="icon"
                className="shrink-0"
                aria-label={t(visible ? "setup.hide" : "setup.reveal")}
                onClick={() => setVisible(!visible)}
              >
                {visible ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </Button>
            </div>
          </Field>
          <Button type="submit" className="mt-1 w-full" disabled={busy}>
            {t("setup.submit")}
          </Button>
        </form>
        {/* Without a setup code, the first SSO sign-in may create the
            account instead; with one it cannot (it has no way to carry it). */}
        {oidc?.enabled && !tokenRequired && (
          <Button asChild variant="outline" className="mt-3 w-full">
            <a href="/api/auth/oidc/login">
              <LogIn className="h-4 w-4" />
              {t("login.oidcPrefix")}
              {oidc.provider_name}
              {t("login.oidcSuffix")}
            </a>
          </Button>
        )}
      </CardContent>
    </>
  );
}

function LookStep({ onNext }: { onNext: () => void }) {
  const { t } = useI18n();
  const { site, reload } = useSite();
  const [name, setName] = useState(site.name);
  const [tagline, setTagline] = useState(site.tagline);
  const [themeId, setThemeId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // The colour is tried on right here; leaving the step without saving puts
  // the saved one back.
  const chosen = THEMES.find((theme) => theme.id === themeId);
  useEffect(() => {
    applyAccent(chosen ? chosen.accent : site.accent);
    return () => applyAccent(site.accent);
  }, [chosen, site.accent]);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      // Read first and written back whole: a content remote may have brought
      // branding of its own, and saving replaces all of it.
      const saved = await api.adminGetSite();
      await api.adminUpdateSite({
        ...saved,
        name: name.trim(),
        tagline: tagline.trim(),
        accent: chosen ? chosen.accent : saved.accent,
        appearance: chosen ? chosen.appearance : (saved.appearance ?? APPEARANCE_DEFAULTS),
        powered_by: saved.powered_by !== false,
        announcement: saved.announcement ?? {},
        custom_css: saved.custom_css ?? "",
        pdf: saved.pdf ?? PDF_DEFAULTS,
      });
      await reload();
      onNext();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t("common.error"));
      setBusy(false);
    }
  }

  return (
    <>
      <StepHeader title={t("setup.lookTitle")} subtitle={t("setup.lookSubtitle")} />
      <CardContent>
        <form onSubmit={onSubmit} className="flex flex-col gap-4">
          <Field id="site-name" label={t("setup.siteName")}>
            <Input id="site-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={200} required autoFocus />
          </Field>
          <Field id="site-tagline" label={t("setup.siteTagline")}>
            <Input id="site-tagline" value={tagline} onChange={(e) => setTagline(e.target.value)} maxLength={200} />
          </Field>
          <fieldset>
            <legend className="mb-1.5 text-sm font-medium">{t("setup.look")}</legend>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {THEMES.map((theme) => (
                <label
                  key={theme.id}
                  className="flex cursor-pointer items-center gap-2 rounded-lg border border-[var(--border)] px-3 py-2 text-sm has-checked:border-[var(--accent)] has-checked:bg-[var(--accent-soft)] has-focus-visible:ring-2 has-focus-visible:ring-[var(--accent)]"
                >
                  <input
                    type="radio"
                    name="theme"
                    className="sr-only"
                    checked={themeId === theme.id}
                    onChange={() => setThemeId(theme.id)}
                  />
                  <span
                    aria-hidden="true"
                    className="h-4 w-4 shrink-0 rounded-full"
                    style={{ background: theme.accent || DEFAULT_ACCENT }}
                  />
                  {t(`admin.theme.${theme.id}` as never)}
                </label>
              ))}
            </div>
          </fieldset>
          <div className="mt-1 flex justify-between gap-2">
            <Button type="button" variant="ghost" onClick={onNext}>
              {t("setup.skip")}
            </Button>
            <Button type="submit" disabled={busy}>
              {t("setup.next")}
            </Button>
          </div>
        </form>
      </CardContent>
    </>
  );
}

function StartStep({ onDone }: { onDone: (path: string) => void }) {
  const { t } = useI18n();
  const [naming, setNaming] = useState(false);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  // What a failed attempt already created, so that trying again carries on
  // instead of making a second project.
  const made = useRef<{ project?: { id: number; slug: string }; category?: { id: number; slug: string } }>({});

  async function createProject(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      const project = (made.current.project ??= await api.adminCreateProject({
        name: name.trim(),
        icon: "",
        color: "",
        description: "",
      }));
      const category = (made.current.category ??= await api.adminCreateCategory(project.id, {
        name: t("setup.starterCategory"),
        icon: "",
      }));
      const page = await api.adminCreatePage({
        title: t("setup.starterTitle"),
        markdown_content: t("setup.starterBody"),
        category_id: category.id,
      });
      onDone(contentPath(project.slug, category.slug, { kind: "page", slug: page.slug }));
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t("common.error"));
      setBusy(false);
    }
  }

  return (
    <>
      <StepHeader title={t("setup.startTitle")} subtitle={t("setup.startSubtitle")} />
      <CardContent className="flex flex-col gap-2">
        {naming ? (
          <form onSubmit={createProject} className="flex flex-col gap-4">
            <Field id="project-name" label={t("setup.projectName")}>
              <Input
                id="project-name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder={t("setup.projectPlaceholder")}
                disabled={busy}
                required
                autoFocus
              />
            </Field>
            <div className="flex justify-between gap-2">
              <Button type="button" variant="ghost" onClick={() => setNaming(false)} disabled={busy}>
                {t("common.back")}
              </Button>
              <Button type="submit" disabled={busy}>
                {t("setup.finish")}
              </Button>
            </div>
          </form>
        ) : (
          <>
            <Option
              icon={<FolderPlus className="h-5 w-5" />}
              title={t("setup.startProject")}
              text={t("setup.startProjectText")}
              onClick={() => setNaming(true)}
            />
            <Option
              icon={<Download className="h-5 w-5" />}
              title={t("setup.startImport")}
              text={t("setup.startImportText")}
              onClick={() => onDone("/admin/import")}
            />
            <Option
              icon={<Compass className="h-5 w-5" />}
              title={t("setup.startLook")}
              text={t("setup.startLookText")}
              onClick={() => onDone("/admin")}
            />
          </>
        )}
      </CardContent>
    </>
  );
}

function Option({ icon, title, text, onClick }: { icon: ReactNode; title: string; text: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex items-start gap-3 rounded-lg border border-[var(--border)] p-3 text-left transition-colors hover:border-[var(--accent)] hover:bg-[var(--accent-soft)]"
    >
      <span className="mt-0.5 text-[var(--accent)]">{icon}</span>
      <span>
        <span className="block text-sm font-semibold">{title}</span>
        <span className="block text-sm text-[var(--muted)]">{text}</span>
      </span>
    </button>
  );
}
