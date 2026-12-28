import { useState, type FormEvent } from "react";
import { toast } from "sonner";
import { Lock } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, ApiError, type Project } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useContentLang } from "@/lib/lang";
import { useDocumentTitle } from "@/lib/site";

/** What a reader without an account sees in front of such a project. */
export function ProjectPassword({ projectSlug }: { projectSlug: string }) {
  const { t } = useI18n();
  const { path } = useContentLang();
  const [password, setPassword] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  useDocumentTitle(t("projectPassword.title"));

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setProblem("");
    try {
      await api.publicOpenProject(projectSlug, password);
      // The tree, the page and the glossary were all refused: start over.
      window.location.reload();
    } catch (err) {
      const status = err instanceof ApiError ? err.status : 0;
      setProblem(t(status === 403 ? "projectPassword.wrong" : status === 429 ? "projectPassword.tooMany" : "common.error"));
      setBusy(false);
    }
  }

  const next = encodeURIComponent(window.location.pathname + window.location.search);
  return (
    <form onSubmit={onSubmit} className="mx-auto mt-16 max-w-sm px-4 text-center">
      <Lock className="mx-auto h-8 w-8 text-[var(--accent)]" aria-hidden="true" />
      <h1 className="mt-4 text-2xl font-semibold tracking-tight">{t("projectPassword.title")}</h1>
      <p className="mt-2 text-[var(--muted)]">{t("projectPassword.hint")}</p>
      <div className="mt-6 flex gap-2">
        <Input
          type="password"
          autoComplete="off"
          autoFocus
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          aria-label={t("projectPassword.label")}
          placeholder={t("projectPassword.label")}
          aria-invalid={problem !== ""}
        />
        <Button type="submit" disabled={busy}>
          {t("projectPassword.open")}
        </Button>
      </div>
      <p role="alert" className="mt-3 min-h-5 text-sm text-[var(--danger)]">
        {problem}
      </p>
      <a href={path(`/login?next=${next}`)} className="text-sm text-[var(--accent)] hover:underline">
        {t("projectPassword.signIn")}
      </a>
    </form>
  );
}

/** In the project's form: set, change or remove it. Applied at once and not
 *  with the form -- it is kept in the database, never in the content. */
export function ProjectPasswordField({ project }: { project: Project }) {
  const { t } = useI18n();
  const [isSet, setIsSet] = useState(Boolean(project.has_password));
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);

  async function save(value: string) {
    setBusy(true);
    try {
      const { has_password } = await api.adminSetProjectPassword(project.id, value);
      setIsSet(has_password);
      setPassword("");
      toast.success(t(has_password ? "projectPassword.saved" : "projectPassword.removed"));
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t("common.error"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-1 flex flex-col gap-1.5 border-t border-[var(--border)] pt-2">
      <label className="text-sm" htmlFor={`project-password-${project.id}`}>
        {t(isSet ? "projectPassword.fieldSet" : "projectPassword.field")}
      </label>
      <div className="flex flex-wrap gap-2">
        <Input
          id={`project-password-${project.id}`}
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          onKeyDown={(e) => {
            // Enter would save the whole form and leave this behind.
            if (e.key !== "Enter") return;
            e.preventDefault();
            if (password) void save(password);
          }}
          className="h-9 min-w-0 flex-1 basis-32"
        />
        <Button type="button" size="sm" variant="outline" disabled={busy || password === ""} onClick={() => void save(password)}>
          {t(isSet ? "projectPassword.change" : "projectPassword.set")}
        </Button>
        {isSet && (
          <Button type="button" size="sm" variant="ghost" disabled={busy} onClick={() => void save("")}>
            {t("projectPassword.remove")}
          </Button>
        )}
      </div>
      <p className="text-xs text-[var(--muted)]">{t("projectPassword.fieldHint")}</p>
    </div>
  );
}
