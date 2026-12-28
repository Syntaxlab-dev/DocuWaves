import { clearReadingCache } from "@/lib/offlineCache";
import { shrinkImage } from "@/lib/shrinkImage";
/** A per-language mapping of a human-readable field, as the content repo's
 *  YAML may spell it (`name: {de: ..., en: ...}`). Empty for the plain-string
 *  form, which is every field on a single-language instance. The resolved
 *  value for the language being read always arrives in the plain field
 *  (`name`) as well, so nothing but the admin form needs to look in here. */
export type LocalizedText = Record<string, string>;

export interface Project {
  id: number;
  /** Only signed-in accounts see it (backend services/visibility.py). */
  private: boolean;
  /** In the admin area: it also opens with a password (backend
   *  services/project_password.py). */
  has_password?: boolean;
  /** Nothing goes live without a second person's approval (backend
   *  services/page_review.py). */
  review_required?: boolean;
  /** Published pages are due for a review this many days after their last
   *  review note; 0 = off (backend services/review_due.py). */
  review_every_days?: number;
  /** Docs-as-code: the pages come from this code repository and are
   *  read-only here (backend services/docs_sync.py); null = edited here. */
  source?: ProjectSource | null;
  name: string;
  name_i18n: LocalizedText;
  slug: string;
  icon: string;
  color: string;
  description: string;
  description_i18n: LocalizedText;
  sort_order: number;
  /** The optional cover, exactly as `_project.yml` spells it: a path
   *  relative to that file (`assets/cover.png`). "" for the projects that
   *  have none, which is every project until someone sets one. Only the
   *  admin form has any use for this -- rendering uses `image_url`. */
  image: string;
  /** ...that path resolved against the content repo, or **null** whenever
   *  it names no real, allowed image inside the project. Null is the single
   *  answer for "no cover set", "file isn't there", "not an image type" and
   *  "points outside the project", so a tile falls back to its icon and
   *  text instead of ever rendering a broken image. */
  image_url: string | null;
}

export interface Category {
  id: number;
  project_id: number;
  name: string;
  name_i18n: LocalizedText;
  slug: string;
  icon: string;
  sort_order: number;
  page_count?: number;
  /** Which documentation version this category belongs to -- "" for a
   *  project that has none, "current" or a frozen id once it has. */
  version: string;
  /** The optional cover as `_category.yml` spells it -- relative to that
   *  file, so `../assets/x.png`. See Project.image / Project.image_url; the
   *  contract is identical, and the resolved URL additionally has to stay
   *  inside this category's own documentation version. */
  image: string;
  image_url: string | null;
  /** The slug of the category this one is nested under, "" at the top
   *  level (`parent:` in `_category.yml`). */
  parent?: string;
}

export interface PageSummary {
  id: number;
  title: string;
  slug: string;
  /** Which language this entry actually IS, and whether that is the one the
   *  reader asked for -- false everywhere on a single-language instance.
   *  A `fallback` entry is a page that exists only in the site's default
   *  language; it is listed (it is readable) and marked, never hidden. */
  language?: string;
  fallback?: boolean;
}

export interface NavPage extends PageSummary {
  sort_order: number;
  status?: PageStatus | "";
}

/** One frozen documentation version of a project, as _versions.yml records
 *  it. The working version is not in this list: it always exists, and its
 *  name comes from `current_label`. */
export interface FrozenVersion {
  id: string;
  label: string;
  released: string;
}

/** The version dimension of whatever is being read, or null for a project
 *  that has no `_versions.yml` at all -- which is what tells the UI there is
 *  no switcher, no banner and no version segment in this project's URLs. */
export interface VersionInfo {
  current_id: string;
  current_label: string;
  /** The version an UNPREFIXED URL shows -- so its links never carry a
   *  version segment, and every link shared before this project was
   *  versioned still points at it. */
  default: string;
  selected: string;
  is_frozen: boolean;
  frozen: FrozenVersion[];
  /** Which versions the thing being read (this page's slug, this category's
   *  slug) exists in, or null for "all of them". The switcher stays on the
   *  same page for a version in this list and falls back to that version's
   *  home for one that isn't -- rather than finding out by 404. */
  available: string[] | null;
}

/** A category as the nav endpoint returns it: `pages` holds only published
 *  ones, and is empty for a category nothing has been published in yet --
 *  the endpoint keeps such a category so the sidebar can decide what to do
 *  with it (it hides it). */
export interface NavCategory extends Category {
  pages: NavPage[];
  /** How far it is nested, 0 at the top. The nav lists categories in
   *  reading order, each followed by the ones under it. */
  depth?: number;
  /** Which documentation versions this category slug exists in. Present
   *  only for a versioned project -- it is what lets the version switcher
   *  stay on this category when the target version has it, and fall back to
   *  that version's home when it doesn't. */
  available_versions?: string[];
}

export interface ProjectSource {
  /** The repository's web address, "" when not given. */
  repo: string;
  branch: string;
  /** The docs folder inside it, "" = the top. */
  path: string;
}

/** One docs-as-code sync, as recorded. */
export interface SyncRun {
  ref: string;
  author: string;
  synced_at: string;
  added: number;
  changed: number;
  removed: number;
  committed: boolean;
}

export interface ProjectNav {
  project: Project;
  categories: NavCategory[];
  versions: VersionInfo | null;
}

/** A page's optional properties (backend content_files.page_meta). Only the
 *  ones that are set; most pages have none. */
export interface PageMeta {
  description?: string;
  image?: string;
  noindex?: boolean;
  aliases?: string[];
  tags?: string[];
  status?: PageStatus | "";
  /** Who to ask about this page. */
  owner?: string;
  /** The last day (2027-01-31) on which it is right. */
  expires?: string;
  on_expiry?: "unpublish" | "";
}

export type PageStatus = "new" | "beta" | "deprecated";

/** One place in a page that could be better (backend services/quality.py). */
export interface QualityFinding {
  /** null for a finding about an image rather than a page. */
  page_id: number | null;
  slug: string;
  title: string;
  language: string;
  category_id: number | null;
  /** 0 when it is about the whole page. */
  line: number;
  detail: string;
  suggestion: string;
}

export type QualityCheckCode =
  | "secret"
  | "broken_link"
  | "draft_link"
  | "missing_alt"
  | "heading_jump"
  | "todo"
  | "expired"
  | "duplicate_title"
  | "duplicate_text"
  | "long_page"
  | "thin_page"
  | "hard_to_read"
  | "wording"
  | "missing_translation"
  | "outdated_translation"
  | "large_image"
  | "moved_link"
  | "orphan"
  | "unused_image";

export interface QualitySummary {
  pages: number;
  score: number;
  errors: number;
  warnings: number;
}

export interface QualityReport extends QualitySummary {
  project_slug: string;
  version: string;
  checks: { code: QualityCheckCode; severity: "error" | "warning" | "hint"; findings: QualityFinding[] }[];
  external_links: { url: string; pages: { slug: string; title: string; line: number }[] }[];
  history: { day: string; score: number; errors: number; warnings: number }[];
}

/** What looks like a key or password in a text that was just saved. */
export interface SecretFound {
  line: number;
  detail: string;
}

export interface LinkingPage {
  title: string;
  slug: string;
  version: string;
  project_slug: string;
  published: boolean;
}

/** Words the search is told about (backend services/search_settings.py). */
export interface SearchPin {
  query: string;
  /** `/p/guide/pages/backups` */
  pages: string[];
}
export interface SearchSettings {
  /** Groups of words that mean the same. */
  synonyms: string[][];
  pins: SearchPin[];
}

export interface SearchStats {
  enabled: boolean;
  searches: { query: string; language: string; project_slug: string; hits: number; last_month: string }[];
  /** `2026-12`, oldest first. */
  months: { month: string; hits: number }[];
}

/** A page as something to link to. */
export interface PageRef {
  title: string;
  page_slug: string;
  project_name: string;
  project_slug: string;
  category_name: string;
  category_slug: string;
  language: string;
  fallback: boolean;
  version: string;
}
export interface IndexEntry extends PageRef {
  tags: string[];
}

/** One of the site's own redirects: an old address, and where it leads. */
export interface Redirect {
  source: string;
  target: string;
}

export interface Page extends PageSummary {
  meta?: PageMeta;
  project_id: number;
  category_id: number;
  language: string;
  /** The documentation version this page IS -- also the directory name its
   *  file sits in, which is what a `../assets/x.png` in its Markdown has to
   *  be resolved against. */
  version: string;
  markdown_content: string;
  sort_order: number;
  published: boolean;
  /** The review note: who marked this text as checked, and on what date
   *  (YYYY-MM-DD). Both "" when there is none, which is every page until
   *  somebody says otherwise. A note, never a signature -- and dropped by
   *  the backend the next time the body is edited, so one that is present
   *  always refers to the words currently on the page. */
  reviewed_by: string;
  reviewed_at: string;
  created_at: string;
  updated_at: string;
  /** The newest commit touching this page's file: when and by whom. Only in
   *  the admin page list, and null for a file the content repo never saw. */
  last_change?: { date: string; author: string } | null;
  /** Fingerprint of title + body as the server has them. Sent back as
   *  `base_revision` on save, so a save on top of someone else's newer
   *  change is refused (409 `page_changed`) instead of silently winning. */
  revision?: string;
  /** The review workflow as the index knows it (list rows): "" | "pending"
   *  | "changes_requested", and whether proposed changes to a live page
   *  wait for approval. */
  review_status?: ReviewStatus;
  has_pending?: boolean;
}

/** What an import would do, or did (backend services/importer.py). */
export interface ImportSummary {
  tool: "word" | "markdown" | "mkdocs" | "gitbook" | "docusaurus" | "obsidian" | "confluence" | "notion" | "bookstack" | "wikijs" | "mediawiki";
  project: { slug: string; name: string; new: boolean };
  categories: { slug: string; name: string; exists: boolean; pages: { title: string; slug: string; source: string }[] }[];
  pages: number;
  assets: number;
  /** `used_on`: the pages that link to it, by title. */
  skipped: { path: string; reason: string; used_on?: string[] }[];
  warnings: { source: string; message: string }[];
}

/** Where an import goes: an existing project, or a new one by name. */
export type ImportTarget = { project: string } | { name: string };

/** One search that found nothing, tallied (backend services/search_gaps.py):
 *  the words, never who searched. */
export interface SearchGap {
  id: number;
  query: string;
  language: string;
  /** "" when the search was not scoped to a project. */
  project_slug: string;
  hits: number;
  /** YYYY-MM-DD */
  first_seen: string;
  last_seen: string;
  /** The same thing typed differently, counted in `hits`. */
  also?: string[];
}

export type ReviewStatus = "" | "pending" | "changes_requested";

/** Where a page stands in the review workflow (backend
 *  services/page_review.py), as the editor gets it. */
export interface ReviewState {
  /** The project needs approval before anything goes live. */
  required: boolean;
  status: ReviewStatus;
  /** Proposed changes to a LIVE page wait in _pending/: the editor shows
   *  them, readers still see the live text. */
  pending: boolean;
  submitted_by: string;
  submitted_at: string;
  /** What the author asked the reviewer to look at. */
  note: string;
  /** What the reviewer asked to change. */
  comment: string;
  decided_by: string;
  /** Who last changed the text -- the one person who may not approve it. */
  changed_by: string;
  /** Notes on passages of the text under review, oldest first. */
  comments?: ReviewComment[];
  /** The Git branch mirroring the proposal (REVIEW_BRANCHES=on), else absent. */
  branch?: string;
}

/** A note on one passage (backend page_review.add_comment). */
export interface ReviewComment {
  id: string;
  /** The passage, as it was selected. */
  quote: string;
  text: string;
  by: string;
  at: string;
  /** Who marked it done; "" while it is open. */
  resolved_by: string;
  /** The passage is no longer in the text -- rewritten since. */
  outdated: boolean;
}

/** One entry of the approval queue. */
export interface ReviewQueueEntry {
  id: number;
  title: string;
  slug: string;
  language: string;
  version: string;
  published: boolean;
  project_slug: string;
  project_name: string;
  category_name: string;
  category_id: number;
  pending: boolean;
  submitted_by: string;
  submitted_at: string;
  note: string;
  changed_by: string;
}

export interface ReviewDiff {
  /** null for a draft: it has never been live. */
  live: { title: string; markdown_content: string } | null;
  proposed: { title: string; markdown_content: string };
  diff: string;
  review: ReviewState;
}

/** A live link that shows one unpublished page to somebody with no login
 *  here, until `expires_at`. The token itself is NOT in here: it is
 *  returned once, when the link is made, and stored only as a hash. */
export interface PreviewLink {
  id: number;
  project_slug: string;
  page_slug: string;
  language: string;
  version: string;
  created_at: string;
  /** YYYY-MM-DD. The link works for all of that day. */
  expires_at: string;
  created_by: string;
}

/** What a preview page loads: one page, published or not, plus how long the
 *  link that reached it is good for. No navigation and no siblings -- the
 *  token reads exactly the page it names. */
export interface PreviewData {
  project: Project;
  category: Category | null;
  page: Page;
  expires_at: string;
}

/** What the admin editor loads: one language's page, plus every language
 *  this page exists in at all -- the tab strip needs the missing ones as
 *  much as the present ones. */
export interface AdminPage extends Page {
  languages: string[];
}

/** A page as the editor opens it: the PROPOSED text when changes wait for
 *  approval, plus the review state. */
export interface EditorPage extends Page {
  review?: ReviewState;
  /** The live title, when a proposal renames the page. */
  live_title?: string;
  /** Docs-as-code: read-only here, and where to change it instead. */
  synced?: boolean;
  source_edit_url?: string;
}

/** A project's versions as the admin panel needs them. `versioned` false is
 *  a project that has never frozen one: its content sits directly in the
 *  project directory, it has no version in its URLs, and `would_move` is
 *  what a first freeze would move into current/. */
export interface AdminVersions {
  versioned: boolean;
  current_id: string;
  current_label: string;
  default: string;
  /** The version the editor writes to: "" while unversioned, else "current". */
  writable: string;
  versions: FrozenVersion[];
  would_move: string[];
}

/** One commit that touched a page's file, as `git log` reports it.
 *
 *  Admin-only, all of it. Every page is a file in the content repo and every
 *  save is a commit, so this history already exists -- but the repo is
 *  private, and author names and commit messages are its internal record. The
 *  public site shows a date and nothing else (see `last_updated` on the page
 *  response), and nothing in here reaches it. */
export interface PageCommit {
  /** The short sha git itself prints -- also what addresses this version in
   *  the two endpoints below. */
  sha: string;
  author: string;
  /** ISO 8601, the commit's author date. */
  date: string;
  subject: string;
  /** The path the file had AT this commit, which is not necessarily its name
   *  today: renaming a page moves its file, and the history follows it. */
  path: string;
  /** Set only on the commit that DID a rename: the name the file had before
   *  it. "" on every other commit. */
  renamed_from: string;
  /** git's status letter for this commit's change to the file: "A" for the
   *  commit that created it -- the one with no predecessor to diff against --
   *  "R" for a rename, "M" for an ordinary edit. */
  status: string;
}

/** A page's history, plus which file it is the history OF. A page's
 *  translations are separate files with separate histories, so `path` (which
 *  carries the language suffix) is what lets the panel say which one is being
 *  shown rather than leaving it to be assumed. */
export interface PageHistory {
  path: string;
  language: string;
  version: string;
  /** The documentation version is frozen: the history reads normally, and
   *  there is nothing here to restore into. */
  frozen: boolean;
  commits: PageCommit[];
}

/** One version of a page: what the file said at that commit, and the change
 *  that commit made to it. */
export interface PageVersion extends PageCommit {
  title: string;
  markdown_content: string;
  published: boolean;
  /** A unified diff, exactly as git prints it. "" when git had nothing to
   *  say. */
  diff: string;
}

export interface SearchResult {
  page_id: number;
  title: string;
  page_slug: string;
  snippet: string;
  project_name: string;
  project_slug: string;
  category_name: string;
  category_slug: string;
  language: string;
  /** The hit is in the site's default language because this page has no
   *  translation into the language searched in. */
  fallback: boolean;
  /** Which documentation version the hit is in -- always the one being read
   *  when the search was scoped to a version, each project's default
   *  otherwise. */
  version: string;
  /** "meaning": found by semantic search alone -- the reader's words may not
   *  be in it, and the snippet is the section that matched. */
  match?: "meaning";
  /** The section that says it: its address inside the page and its heading,
   *  "" when the hit is the page as a whole. */
  anchor?: string;
  section?: string;
  /** Put on top for these words by the people who run the site. */
  pinned?: boolean;
  /** YYYY-MM-DD, "" when unknown. */
  last_updated?: string;
}

/** viewer reads the admin area, editor writes the documentation, admin also
 *  manages accounts, tokens, branding, diagnostics and the export. The
 *  backend decides all of this in one place (backend/app/auth_guard.py);
 *  everything the frontend does with a role is about not OFFERING a button
 *  that would be refused. */
export type Role = "reader" | "viewer" | "editor" | "admin";

export interface AuthStatus {
  setup_required: boolean;
  /** Only while setup_required: the instance was installed with a setup
   *  code (SETUP_TOKEN), and the setup screen has to ask for it. */
  setup_token_required?: boolean;
  authenticated: boolean;
  username: string | null;
  /** null while signed out. */
  role: Role | null;
  /** Everything can be read and nothing changed (backend
   *  services/maintenance.py). Only for signed-in accounts. */
  maintenance?: Maintenance | null;
  /** Exceptions to `role` per project, {project slug: role} (backend
   *  services/project_access.py). Only viewer and editor accounts have any. */
  project_roles?: Record<string, ProjectRole>;
}

export type Maintenance = { on: boolean; note: string; by: string; since: string };

/** One browser this account is signed in with (backend
 *  services/session_registry_store.py). `id` is a handle, not the session. */
export type OwnSession = {
  id: string;
  created_at: string;
  last_seen_at: string;
  address: string;
  user_agent: string;
  current: boolean;
};

/** backend services/webhooks.py: the addresses by host, never in full. */
export type Webhooks = {
  targets: { host: string; format: string; events: string[]; projects: string[] }[];
  deliveries: {
    id: number;
    at: string;
    target: string;
    event: string;
    subject: string;
    state: "ok" | "waiting" | "failed";
    attempts: number;
    answer: string;
  }[];
};

/** backend services/page_views.py. `before` is the period before this one. */
export type PageViews = {
  enabled: boolean;
  pages: { project_slug: string; page_slug: string; title: string; views: number; before: number }[];
  days: { day: string; views: number }[];
};

/** A finding with a next step (backend services/advice.py). */
export type Advice = {
  id: string;
  severity: "error" | "warning" | "hint";
  values: { n?: number; name?: string; free?: number };
};

/** Where the space goes (backend services/storage.py). */
export type StorageUsage = {
  projects: { slug: string; name: string; text_bytes: number; file_bytes: number; files: number }[];
  biggest: { path: string; bytes: number }[];
  history_bytes: number;
  database_bytes: number;
};

/** What a bulk action on pages does (backend routers/admin_content.py). */
/** Search and replace across a project (backend services/search_replace.py). */
export type ReplaceQuery = {
  find: string;
  replace: string;
  case_sensitive: boolean;
  whole_word: boolean;
  version?: string;
};
export type ReplaceMatchPage = {
  id: number;
  title: string;
  slug: string;
  language: string;
  category: string;
  published: boolean;
  proposal: boolean;
  becomes_proposal: boolean;
  revision: string;
  count: number;
  snippets: { before: string; match: string; after: string }[];
};
export type ReplacePreview = { pages: ReplaceMatchPage[]; total: number };
export type ReplaceResult = {
  done: { id: number; count: number; proposal: boolean }[];
  skipped: { id: number; reason: string }[];
  replacements: number;
};

/** Import from a Git repository (backend services/import_git.py). The
 *  token opens a private repository for this one clone and is not stored. */
export type GitImportSource = { url: string; branch: string; path: string; token: string };

export type BulkAction = "publish" | "unpublish" | "move" | "delete" | "set";

/** A draft's scheduled publication (backend services/scheduled_publish.py). */
export interface PageSchedule {
  publish_at: string;
  scheduled_by: string;
}

/** One entry of the admin log (backend services/admin_log.py). */
export interface AdminLogEntry {
  id: number;
  at: string;
  actor: string;
  address: string;
  action: string;
  target: string;
  detail: string;
}

/** E-mail notifications an account can choose (backend services/mail_notifications.py). */
export type NotificationKind = "review_requested" | "review_decided" | "changed" | "mentioned" | "weekly";

export interface NotificationSettings {
  email: string;
  notify: NotificationKind[];
  /** false = this instance has no SMTP server; nothing is ever sent. */
  enabled: boolean;
  kinds: NotificationKind[];
}

/** What a permission per project can say: read only, or may write. */
export type ProjectRole = "viewer" | "editor";

export interface User {
  username: string;
  role: Role;
  created_at: string;
  last_login_at: string;
  /** How many sessions this account has open right now -- so an admin who
   *  removes somebody can see that it took effect. */
  sessions: number;
  /** Whether the account signs in with a second factor. */
  mfa: boolean;
  /** Exceptions to `role`, per project slug. */
  projects: Record<string, ProjectRole>;
}

/** What a password login answers: done, or "now the second factor". */
export type LoginResult =
  | { ok: true }
  | { ok: false; mfa_required: true; methods: MfaMethod[] };

export type MfaMethod = "webauthn" | "totp" | "recovery";

/** An account's own two-factor sign-in (backend routers/mfa.py). */
export interface MfaStatus {
  enabled: boolean;
  keys: { id: number; name: string; created_at: string; last_used_at: string }[];
  totp: boolean;
  recovery_codes_left: number;
  /** Only in the answer that created them, and only once. */
  recovery_codes?: string[] | null;
}

/** One commit to the content repo, for the admin activity feed (backend
 *  services/activity.py). */
export interface FoundPage {
  page_id: number;
  title: string;
  slug: string;
  language: string;
  category_id: number;
  category_name: string;
  project_slug: string;
  project_name: string;
  published: boolean;
}

export interface ActivityEntry {
  sha: string;
  date: string;
  author: string;
  message: string;
  pages: {
    project_slug: string;
    project_name: string;
    version: string;
    slug: string;
    language: string;
    /** A proposal waiting for approval, not the live page. */
    pending: boolean;
    /** "" = no page has this slug any more. */
    title: string;
    /** Where the editor finds the page now; 0 when it is gone. */
    category_id: number;
    /** git's A / M / D. */
    status: string;
  }[];
  /** Project, category and other non-page files the commit touched. */
  other_files: number;
}

export interface OidcStatus {
  enabled: boolean;
  provider_name: string;
}

export interface Asset {
  filename: string;
  size: number;
  /** The relative path to paste into a page, e.g. `../assets/shot.png`.
   *  Also what a CATEGORY's cover `image:` needs -- `_category.yml` sits
   *  one directory above assets/, exactly like a page does. */
  markdown_path: string;
  /** The path relative to the PROJECT directory, e.g. `assets/shot.png` (or
   *  `current/assets/shot.png` once the project is versioned) -- what a
   *  project's cover `image:` needs, since `_project.yml` stays at the
   *  project level. */
  project_path: string;
  /** The same file as the public endpoint serves it -- for previewing. */
  url: string;
}

export interface FooterLink {
  label: string;
  url: string;
  /** The footer column it sits under; none = the line below the columns. */
  column?: string;
}

/** The look beyond the accent colour. */
export interface SiteAppearance {
  surface: "cool" | "neutral" | "warm";
  radius: "medium" | "sharp" | "round";
  header: "plain" | "accent";
}

/** The bar across the top of every public page; `{}` when there is none. */
export interface SiteAnnouncement {
  text?: string;
  text_i18n?: LocalizedText;
  link?: string;
}

/** This instance's branding, resolved from content/_site.yml in the content
 *  repo (not from the database -- see the backend's site_branding.py). Every
 *  field always arrives filled in: `accent` is "" when none is configured
 *  (meaning "keep the built-in one, which differs per colour scheme"), and a
 *  `*_url` is null whenever the configured file doesn't resolve to a real
 *  allowed image, so the UI falls back instead of showing a broken one. */
/** How printouts look (branding `pdf:`; see lib/printBranding.tsx). */
export interface SitePdf {
  template: "classic" | "band" | "minimal";
  /** One line each; {project} {version} {title} {date} {site} are filled in. */
  header: string;
  footer: string;
  page_numbers: boolean;
  /** The logo on the cover of a printed manual. */
  logo: boolean;
}

export interface SiteBranding {
  /** Opened pages are counted here (PAGE_VIEWS). */
  page_views?: boolean;
  /** The CONTENT languages this instance is configured for, in order, the
   *  first being the default. Empty = single-language: no URL prefix, no
   *  switcher, no per-language fields anywhere in the admin UI. This is not
   *  the interface language (see lib/i18n.tsx), which is a separate thing a
   *  reader picks for themselves. */
  languages: string[];
  default_language: string;
  name: string;
  name_i18n: LocalizedText;
  tagline: string;
  tagline_i18n: LocalizedText;
  footer_text_i18n: LocalizedText;
  logo: string;
  logo_url: string | null;
  logo_dark: string;
  logo_dark_url: string | null;
  favicon: string;
  favicon_url: string | null;
  accent: string;
  footer_text: string;
  footer_links: FooterLink[];
  /** The "Made with DocuWaves" footer line. Optional for a stale cached copy. */
  powered_by?: boolean;
  announcement?: SiteAnnouncement;
  appearance?: SiteAppearance;
  /** Extra CSS for the public site, from the branding form. */
  custom_css?: string;
  /** Umami, or an empty object for an instance that measures nothing --
   *  which is the default. Not a secret: the moment it is set, the script
   *  tag it describes is in the head of every public page. The tag itself is
   *  written SERVER-side (backend/app/services/seo.py), so nothing in the
   *  browser has to inject it; this is here for the admin form. */
  analytics: SiteAnalytics;
  /** Always present from the server; optional for a stale cached copy. */
  pdf?: SitePdf;
  /** Present on the PUBLIC branding response only -- it describes the
   *  instance's environment (env vars), not the `_site.yml` the admin form
   *  edits, so the admin response does not carry it. */
  /** Whether there are private projects -- only then does the header offer
   *  "Sign in". */
  sign_in?: boolean;
  /** A public demo (backend services/demo.py): its login is shown on the
   *  sign-in page, on purpose. */
  demo?: { enabled: boolean; username?: string; password?: string };
  chat?: ChatStatus;
}

/** What the diagnostics page is built from. Everything here is either a
 *  count, a size, a path or a boolean -- deliberately no token values, no
 *  password hash, no remote URL (it carries the push token) and no
 *  environment dump, because this is a page operators screenshot. */
/** Whether a newer DocuWaves release exists (backend services/update_check.py). */
export interface UpdateCheck {
  enabled: boolean;
  current: string;
  latest: string | null;
  url: string | null;
  newer: boolean;
}

export interface Diagnostics {
  instance: {
    /** "1.0.0", "latest" (a build of main) or "dev" (a checkout run by hand). */
    version: string;
    /** The commit the image was built from; empty for "dev". */
    revision: string;
    python: string;
    database: string;
    content_repo_path: string;
    sqlite_path: string;
    public_base_url: string;
    languages: string[];
    default_language: string;
    sync_interval_seconds: number;
    chat: ChatStatus;
    /** Finding pages by meaning (backend services/semantic_search.py). */
    semantic_search?: {
      enabled: boolean;
      model: string;
      indexing: boolean;
      chunks: number;
      embedded: number;
      last_error: string;
      last_error_at: string;
    };
    error?: string;
  };
  content: {
    projects: number;
    categories: number;
    pages: number;
    published: number;
    drafts: number;
    versions: Record<string, string[]>;
    error?: string;
  };
  storage: {
    content_files: number;
    content_bytes: number;
    database_bytes: number;
    disk_total_bytes: number;
    disk_free_bytes: number;
    error?: string;
  };
  operations: {
    api_tokens: number;
    preview_links: number;
    feedback_votes: number;
    last_sync: string;
    conflicts: { project: string; slug: string; language: string; version: string; category: string; kept_in: string }[];
    error?: string;
  };
  repo: ContentRepoStatus;
  advice?: Advice[];
  usage?: StorageUsage;
  /** `skipped` = not applicable here (the remote check on a local-only
   *  instance), which is not the same as passing and not the same as
   *  failing. */
  checks: { id: string; ok: boolean; detail: string; skipped?: boolean }[];
}

/** What an export would contain, asked before the download is started. */
export interface ExportSummary {
  files: number;
  bytes: number;
  feedback_votes: number;
  history: boolean;
}

/** What the editor's writing help can do with a selection (backend
 *  services/writing_help.py). */
export type WritingAction = "rephrase" | "shorten" | "simplify" | "fix" | "summarize";

/** Whether an operator has configured a model for the documentation chat,
 *  and which one. Carries no key and no endpoint secret -- what it says is
 *  what a reader is entitled to know before typing a question. Absent on
 *  the admin branding response, which is about the file rather than about
 *  the instance's environment. */
export interface ChatStatus {
  enabled: boolean;
  model: string;
  endpoint: string;
  max_question_length: number;
}

/** One answer, and every page it was built from -- `cited` marking the ones
 *  the answer actually used. `no_sources` is the honest case: nothing in the
 *  documentation matched, so no model was asked and nothing was invented. */
export interface ChatAnswer {
  answer: string;
  no_sources: boolean;
  sources: {
    n: number;
    title: string;
    project_slug: string;
    page_slug: string;
    version: string;
    language: string;
    cited: boolean;
  }[];
}

export interface SiteAnalytics {
  umami_url?: string;
  umami_website_id?: string;
}

export interface SiteAsset {
  filename: string;
  size: number;
  url: string;
}

/** An API token as the admin list shows it -- the value itself is NEVER in
 *  here, because it is never stored (only a SHA-256 hash is). `expires_at`
 *  is "" for a token that never expires, `last_used_at` "" for one nothing
 *  has authenticated with yet. */
export interface ApiToken {
  id: number;
  name: string;
  /** "read" or "write" (write implies read) for the MCP endpoint, or
   *  "sync" for docs-as-code (backend services/docs_sync.py). */
  scope: string;
  expires_at: string;
  created_at: string;
  last_used_at: string;
  /** The one project a sync token may update; "" otherwise. */
  project?: string;
  /** Whole days until it stops working, negative when it has; null for one
   *  that never expires. */
  days_left?: number | null;
}

/** The create response, and the ONE moment the token value exists outside
 *  the server. It cannot be fetched again -- a lost token is replaced, not
 *  looked up -- which is why the UI shows it as a one-time reveal. */
export interface CreatedApiToken extends ApiToken {
  token: string;
}

export interface ContentRepoStatus {
  /** Always true -- there is always a content repository. Kept because the
   *  API still answers it; nothing in the UI branches on it any more. */
  configured: boolean;
  /** What kind of repository this is, and the only field the status bar
   *  branches on. `local`: versioned inside the data volume with no remote
   *  -- the default, and a complete state, not a half-configured one.
   *  `remote`: a remote is configured and this instance pushes to it.
   *  `unrelated`: a remote is configured whose history has nothing in
   *  common with this instance's, so nothing is pushed to it and `error`
   *  says what to do about it. */
  mode: "local" | "remote" | "unrelated";
  has_remote: boolean;
  /** About the REMOTE being reachable, so false in local mode -- which is
   *  not a failure. `mode` is what says which. */
  connected: boolean;
  branch: string | null;
  last_commit: { sha: string; message: string; date: string } | null;
  error: string | null;
  /** Can the remote be read by anybody? (backend services/repo_exposure.py)
   *  visibility is null on a local-only instance -- nothing to expose. */
  exposure?: {
    remote: string;
    visibility: "public" | "private" | "unknown" | null;
    private_projects: number;
  };
}

/** The admin forms' write shapes. `*_i18n` is sent only by a multilingual
 *  instance (the backend drops anything else), so a single-language install
 *  posts exactly the body it always posted. */
export interface ProjectInput {
  name: string;
  icon: string;
  color: string;
  description: string;
  /** The cover path to store, or "" to clear it (which removes the key from
   *  `_project.yml` rather than writing it empty). Never a URL. */
  image?: string;
  name_i18n?: LocalizedText;
  description_i18n?: LocalizedText;
  private?: boolean;
  /** Required to make a project private while the content repo is public. */
  acknowledge_public_repo?: boolean;
  review_required?: boolean;
  review_every_days?: number;
  source?: ProjectSource | null;
}

/** A published page whose review note is too old, or missing. */
export interface ReviewDuePage {
  page_id: number;
  title: string;
  slug: string;
  language: string;
  reviewed_by: string;
  reviewed_at: string;
  /** null = never reviewed. */
  days_overdue: number | null;
  project_slug: string;
  project_name: string;
  category_name: string;
  category_id: number;
  review_every_days: number;
}

export interface CategoryInput {
  name: string;
  icon: string;
  /** As ProjectInput.image, in the `../assets/…` form a `_category.yml`
   *  uses. */
  image?: string;
  name_i18n?: LocalizedText;
  /** The slug to nest under, "" for the top level. Left out on an update,
   *  the category keeps the one it has. */
  parent?: string;
}

/** One of the four skeletons a new page can start from. The Markdown comes
 *  with the list -- there are four of them and they are a couple of KB, so a
 *  second round trip at the moment the author picks one would buy nothing. */
export interface PageTemplate {
  id: string;
  name: string;
  description: string;
  markdown: string;
  /** Saved on this site (content/_templates), so it can be deleted here. */
  own: boolean;
}

/** An author's note on a page (backend services/page_notes.py). */
export interface PageNote {
  id: number;
  author: string;
  text: string;
  created_at: string;
}

/** A page that can be brought back (backend services/trash.py). */
export interface DeletedPage {
  sha: string;
  date: string;
  author: string;
  project_slug: string;
  project_name: string;
  slug: string;
  title: string;
  languages: string[];
}

export interface PageInput {
  title: string;
  markdown_content: string;
  category_id: number;
  /** Which language is being written. Omitted = the site's default. */
  language?: string;
  /** Set only when creating a TRANSLATION: the existing page's slug, which
   *  its translations share. Omitted = a new page, slug from the title. */
  slug?: string;
  /** The `revision` the editor loaded; see Page.revision. */
  base_revision?: string;
  /** What this change is about, shown in the page's history. */
  note?: string;
}

class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

/** The API's answer for a private project that opens with a password
 *  (backend services/project_password.py). */
export function wantsPassword(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401 && error.message === "project_password_required";
}

export type FeedbackSummary = {
  project_slug: string;
  page_slug: string;
  language: string;
  version: string;
  helpful: number;
  not_helpful: number;
  total: number;
  last_vote: string;
  comments: number;
};

export type FeedbackComment = {
  project_slug: string;
  page_slug: string;
  language: string;
  version: string;
  helpful: boolean;
  created_at: string;
  comment: string;
};

/** A project (or one category) in reading order, for the print view. */
export interface Book {
  project: Project;
  versions: VersionInfo | null;
  categories: {
    name: string;
    slug: string;
    icon: string;
    /** Nesting depth, 0 for the top -- counted from the printed category
     *  when only one is printed. */
    depth?: number;
    pages: {
      title: string;
      slug: string;
      language: string;
      version: string;
      fallback: boolean;
      markdown_content: string;
    }[];
  }[];
}

/** Somebody else with the same page open in the editor (backend
 *  services/editing_presence.py). */
export interface PresenceEntry {
  username: string;
  /** Unix seconds -- when they opened it. */
  since: number;
  seconds: number;
  dirty: boolean;
  /** The caller's own account, in another browser tab. */
  same_account: boolean;
}

/** One entry of the public changelog (backend services/changelog.py). */
export interface ChangelogEntry {
  kind: "new" | "updated";
  /** YYYY-MM-DD */
  date: string;
  timestamp: string;
  title: string;
  summary: string;
  page_slug: string;
  language: string;
  project_slug: string;
  project_name: string;
  category_name: string;
}

/** One file in a `_snippets/` directory (see services/snippets.py). */
export interface SnippetFile {
  name: string;
  /** "" = every language. */
  language: string;
  content: string;
}

/** When the page shown offline was fetched, for the notice that says so
 *  (lib/offline.ts). Read here because only the response knows: a copy from
 *  the service worker still carries the date the server sent it with. */
let copyDate = "";
const copyListeners = new Set<() => void>();
function noteCopyDate(res: Response): void {
  if (navigator.onLine !== false || !res.ok) return;
  const date = res.headers.get("Date") ?? "";
  if (!/\/pages\//.test(res.url) || date === copyDate) return;
  copyDate = date;
  copyListeners.forEach((listener) => listener());
}
export const offlineCopy = {
  subscribe(listener: () => void): () => void {
    copyListeners.add(listener);
    return () => copyListeners.delete(listener);
  },
  date: () => copyDate,
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  noteCopyDate(res);
  if (!res.ok) {
    // HTTP/2 has no status text: without a JSON body (a proxy's error
    // page, a gateway timeout) the status code is all there is to show.
    let detail = res.statusText || `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {
      // no JSON body
    }
    throw new ApiError(res.status, typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

/** Same error handling as request(), but sends the File's raw bytes as the
 *  body -- the upload endpoint takes the image that way (and the filename as
 *  a query parameter) rather than as a multipart form, so no Content-Type
 *  header of our own here: whatever the browser puts on it is ignored
 *  server-side and the bytes are validated instead. */
async function upload<T>(path: string, file: File): Promise<T> {
  const res = await fetch(path, { method: "POST", body: file });
  if (!res.ok) {
    // HTTP/2 has no status text: without a JSON body (a proxy's error
    // page, a gateway timeout) the status code is all there is to show.
    let detail = res.statusText || `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {
      // no JSON body
    }
    throw new ApiError(res.status, typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return res.json();
}

/** `?lang=<code>&version=<id>` for the public endpoints, or nothing at all
 *  when the instance is single-language and the project unversioned (both
 *  are "" then) -- so an unprefixed, unversioned install's requests stay
 *  byte-for-byte the ones it made before. */
function contentQuery(lang?: string, version?: string): string {
  const parts: string[] = [];
  if (lang) parts.push(`lang=${encodeURIComponent(lang)}`);
  if (version) parts.push(`version=${encodeURIComponent(version)}`);
  return parts.length ? `?${parts.join("&")}` : "";
}

export const api = {
  // Auth
  authStatus: () => request<AuthStatus>("/api/auth/status"),
  setup: (username: string, password: string, setupToken = "") =>
    request("/api/auth/setup", {
      method: "POST",
      body: JSON.stringify({ username, password, setup_token: setupToken }),
    }),
  login: (username: string, password: string) =>
    request<LoginResult>("/api/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }),
  // Empties the offline reading cache too: it may hold private projects.
  logout: () => request("/api/auth/logout", { method: "POST" }).finally(() => clearReadingCache()),
  notifications: () => request<NotificationSettings>("/api/auth/notifications"),
  setNotifications: (email: string, notify: NotificationKind[]) =>
    request<Omit<NotificationSettings, "kinds">>("/api/auth/notifications", {
      method: "PUT",
      body: JSON.stringify({ email, notify }),
    }),
  testNotification: () => request<{ ok: boolean }>("/api/auth/notifications/test", { method: "POST" }),
  changePassword: (currentPassword: string, newPassword: string) =>
    request("/api/auth/password", {
      method: "POST",
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    }),
  oidcStatus: () => request<OidcStatus>("/api/auth/oidc/status"),

  // Two-factor sign-in: the second step of a login
  mfaLoginKeyOptions: () =>
    request<Record<string, unknown>>("/api/auth/mfa/login/webauthn/options", { method: "POST" }),
  mfaLoginKey: (credential: unknown) =>
    request<{ ok: boolean }>("/api/auth/mfa/login/webauthn", { method: "POST", body: JSON.stringify({ credential }) }),
  mfaLoginTotp: (code: string) =>
    request<{ ok: boolean }>("/api/auth/mfa/login/totp", { method: "POST", body: JSON.stringify({ code }) }),
  mfaLoginRecovery: (code: string) =>
    request<{ ok: boolean; recovery_codes_left: number }>("/api/auth/mfa/login/recovery", {
      method: "POST",
      body: JSON.stringify({ code }),
    }),

  // Two-factor sign-in: this account's own settings
  mfaStatus: () => request<MfaStatus>("/api/auth/mfa"),
  mfaKeyOptions: () => request<Record<string, unknown>>("/api/auth/mfa/keys/options", { method: "POST" }),
  mfaAddKey: (name: string, credential: unknown) =>
    request<MfaStatus>("/api/auth/mfa/keys", { method: "POST", body: JSON.stringify({ name, credential }) }),
  mfaDeleteKey: (id: number, password: string) =>
    request<MfaStatus>(`/api/auth/mfa/keys/${id}/delete`, { method: "POST", body: JSON.stringify({ password }) }),
  mfaTotpSetup: () => request<{ secret: string; uri: string }>("/api/auth/mfa/totp/setup", { method: "POST" }),
  mfaTotpConfirm: (code: string) =>
    request<MfaStatus>("/api/auth/mfa/totp/confirm", { method: "POST", body: JSON.stringify({ code }) }),
  mfaTotpDisable: (password: string) =>
    request<MfaStatus>("/api/auth/mfa/totp/disable", { method: "POST", body: JSON.stringify({ password }) }),
  mfaNewRecoveryCodes: (password: string) =>
    request<MfaStatus>("/api/auth/mfa/recovery", { method: "POST", body: JSON.stringify({ password }) }),

  // Admin: content repo
  contentRepoStatus: () => request<ContentRepoStatus>("/api/admin/content-repo/status"),
  contentRepoSync: () => request("/api/admin/content-repo/sync", { method: "POST" }),
  adminPresenceBeat: (pageId: number, tab: string, dirty: boolean) =>
    request<{ others: PresenceEntry[] }>(`/api/admin/pages/${pageId}/presence`, {
      method: "POST",
      body: JSON.stringify({ tab, dirty }),
    }),
  adminPresenceRead: (pageId: number, tab: string) =>
    request<{ others: PresenceEntry[] }>(`/api/admin/pages/${pageId}/presence?tab=${encodeURIComponent(tab)}`),
  /** keepalive: also sent while the tab is being closed. */
  adminPresenceLeave: (pageId: number, tab: string) =>
    request(`/api/admin/pages/${pageId}/presence?tab=${encodeURIComponent(tab)}`, { method: "DELETE", keepalive: true }),
  adminCategoryPresence: (categoryId: number) =>
    request<{ pages: Record<string, { username: string; dirty: boolean }[]> }>(
      `/api/admin/categories/${categoryId}/presence`,
    ),
  adminListSnippets: (project: string, version: string) =>
    request<{ variables: string; snippets: SnippetFile[]; frozen: boolean }>(
      `/api/admin/snippets?project=${encodeURIComponent(project)}&version=${encodeURIComponent(version)}`,
    ),
  adminWriteVariables: (data: { project: string; version: string; text: string }) =>
    request("/api/admin/variables", { method: "PUT", body: JSON.stringify(data) }),
  adminWriteSnippet: (name: string, data: { project: string; version: string; language: string; content: string }) =>
    request(`/api/admin/snippets/${encodeURIComponent(name)}`, { method: "PUT", body: JSON.stringify(data) }),
  adminDeleteSnippet: (name: string, where: { project: string; version: string; language: string }) =>
    request(
      `/api/admin/snippets/${encodeURIComponent(name)}?project=${encodeURIComponent(where.project)}` +
        `&version=${encodeURIComponent(where.version)}&language=${encodeURIComponent(where.language)}`,
      { method: "DELETE" },
    ),
  /** The Markdown as readers will get it: snippets and variables filled in. */
  resolveMarkdown: (data: { project_slug: string; version: string; language: string; markdown: string }) =>
    request<{ markdown: string }>("/api/admin/resolve-markdown", { method: "POST", body: JSON.stringify(data) }),

  // Admin: projects
  adminListProjects: () => request<{ projects: Project[] }>("/api/admin/projects"),
  adminCreateProject: (data: ProjectInput) =>
    request<{ id: number; slug: string }>("/api/admin/projects", { method: "POST", body: JSON.stringify(data) }),
  // Answers with the slug the project now HAS -- renaming one moves its
  // directory, and the reindex that follows keys rows by slug, so the row
  // this call started from is gone and the project has a new id too. The
  // admin panel re-selects by this slug rather than by the id it sent.
  adminUpdateProject: (id: number, data: ProjectInput) =>
    request<{ ok: boolean; slug: string }>(`/api/admin/projects/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  adminMoveProject: (id: number, direction: -1 | 1) =>
    request(`/api/admin/projects/${id}/move?direction=${direction}`, { method: "POST" }),
  adminDeleteProject: (id: number) => request(`/api/admin/projects/${id}`, { method: "DELETE" }),

  // Admin: categories
  adminListCategories: (projectId: number, version?: string) =>
    request<{ categories: Category[] }>(
      `/api/admin/projects/${projectId}/categories${version ? `?version=${encodeURIComponent(version)}` : ""}`,
    ),
  adminCreateCategory: (projectId: number, data: CategoryInput) =>
    request<{ id: number; slug: string }>(`/api/admin/projects/${projectId}/categories`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  /** Answers with the category's resulting slug, for the same reason
   *  adminUpdateProject does. */
  adminUpdateCategory: (id: number, data: CategoryInput) =>
    request<{ ok: boolean; slug: string }>(`/api/admin/categories/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  adminMoveCategory: (id: number, direction: -1 | 1) =>
    request(`/api/admin/categories/${id}/move?direction=${direction}`, { method: "POST" }),
  /** Sibling categories in this order (drag and drop). */
  adminOrderCategories: (ids: number[]) =>
    request(`/api/admin/categories/${ids[0]}/siblings/order`, {
      method: "POST",
      body: JSON.stringify({ category_ids: ids }),
    }),
  /** A category's pages in this order (drag and drop). */
  adminOrderPages: (categoryId: number, pageIds: number[]) =>
    request(`/api/admin/categories/${categoryId}/pages/order`, {
      method: "POST",
      body: JSON.stringify({ page_ids: pageIds }),
    }),
  adminDeleteCategory: (id: number) => request(`/api/admin/categories/${id}`, { method: "DELETE" }),

  // Admin: pages
  adminListPages: (categoryId: number) => request<{ pages: Page[] }>(`/api/admin/categories/${categoryId}/pages`),
  adminGetPage: (id: number) => request<AdminPage>(`/api/admin/pages/${id}`),
  /** By slug + language, for the editor's language tabs: `page` is null for
   *  a language this page has no version in yet (a tab to create, not an
   *  error), and `languages` is every language it does exist in. */
  adminFindPage: (projectSlug: string, pageSlug: string, language: string, version?: string) =>
    request<{ page: EditorPage | null; languages: string[]; frozen: boolean }>(
      `/api/admin/projects/${encodeURIComponent(projectSlug)}/pages/by-slug/${encodeURIComponent(pageSlug)}` +
        `?language=${encodeURIComponent(language)}${version ? `&version=${encodeURIComponent(version)}` : ""}`,
    ),
  adminCreatePage: (data: PageInput) =>
    request<{ id: number; slug: string; language: string; secrets?: SecretFound[] }>("/api/admin/pages", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  // Answers with the page's id, which a rename CHANGES -- the file moves and
  // the reindex keys rows by (version, slug, language). Anything following up
  // on the same page must use the id this returns, not the one it sent.
  adminUpdatePage: (id: number, data: PageInput) =>
    request<{
      ok: boolean;
      id: number;
      slug: string;
      reviewed_by: string;
      reviewed_at: string;
      revision: string;
      /** Whether the save went live or became a proposal, and where the
       *  review stands now. */
      review: ReviewState | null;
      /** Pages whose links now name this page's new address. */
      links_updated?: number;
      secrets?: SecretFound[];
    }>(
      `/api/admin/pages/${id}`,
      {
        method: "PUT",
        body: JSON.stringify(data),
      },
    ),
  adminPageTemplates: (language: string) =>
    request<{ templates: PageTemplate[] }>(
      `/api/admin/page-templates${language ? `?language=${encodeURIComponent(language)}` : ""}`,
    ),
  adminSaveTemplate: (data: { name: string; description: string; page_id: number }) =>
    request("/api/admin/page-templates", { method: "POST", body: JSON.stringify(data) }),
  adminDeleteTemplate: (slug: string) =>
    request(`/api/admin/page-templates/${encodeURIComponent(slug)}`, { method: "DELETE" }),
  adminDuplicatePage: (id: number) =>
    request<{ id: number; slug: string; language: string; title: string }>(`/api/admin/pages/${id}/duplicate`, {
      method: "POST",
    }),
  adminMovePageTo: (id: number, categoryId: number) =>
    request<{ project_slug: string; slug: string; draft: boolean; links_updated: number }>(
      `/api/admin/pages/${id}/move-to`,
      { method: "POST", body: JSON.stringify({ category_id: categoryId }) },
    ),
  adminTrash: () => request<{ pages: DeletedPage[] }>("/api/admin/trash"),
  adminRestoreDeleted: (page: Pick<DeletedPage, "sha" | "project_slug" | "slug">) =>
    request<{ project_slug: string; category_id: number; slug: string; language: string }>("/api/admin/trash/restore", {
      method: "POST",
      body: JSON.stringify({ sha: page.sha, project_slug: page.project_slug, slug: page.slug }),
    }),
  adminPageNotes: (id: number) => request<{ notes: PageNote[] }>(`/api/admin/pages/${id}/notes`),
  adminAddNote: (id: number, text: string) =>
    request<{ notes: PageNote[] }>(`/api/admin/pages/${id}/notes`, { method: "POST", body: JSON.stringify({ text }) }),
  adminDeleteNote: (id: number, noteId: number) =>
    request<{ notes: PageNote[] }>(`/api/admin/pages/${id}/notes/${noteId}`, { method: "DELETE" }),
  adminPeople: () => request<{ people: string[] }>("/api/admin/people"),
  adminCalendar: () => request<{ path: string }>("/api/admin/calendar"),
  adminPublishPage: (id: number, published: boolean) =>
    request(`/api/admin/pages/${id}/publish?published=${published}`, { method: "POST" }),
  /** An empty `reviewedBy` takes the note off again. The DATE is never sent:
   *  the server stamps its own, so a review note cannot claim a day it was
   *  not made on. */
  adminReviewPage: (id: number, reviewedBy: string) =>
    request<{ reviewed_by: string; reviewed_at: string }>(`/api/admin/pages/${id}/review`, {
      method: "POST",
      body: JSON.stringify({ reviewed_by: reviewedBy }),
    }),

  // Admin: approval before publishing (backend services/page_review.py).
  // Each action answers with the page as the editor should now show it.
  adminReviewQueue: () => request<{ reviews: ReviewQueueEntry[]; count: number }>("/api/admin/reviews"),
  adminReviewDiff: (id: number) => request<ReviewDiff>(`/api/admin/pages/${id}/review/diff`),
  adminReviewSubmit: (id: number, note: string) =>
    request<EditorPage>(`/api/admin/pages/${id}/review/submit`, { method: "POST", body: JSON.stringify({ note }) }),
  adminReviewApprove: (id: number) =>
    request<EditorPage>(`/api/admin/pages/${id}/review/approve`, { method: "POST" }),
  adminReviewRequestChanges: (id: number, comment: string) =>
    request<EditorPage>(`/api/admin/pages/${id}/review/request-changes`, {
      method: "POST",
      body: JSON.stringify({ comment }),
    }),
  adminReviewComment: (id: number, quote: string, text: string) =>
    request<EditorPage>(`/api/admin/pages/${id}/review/comments`, {
      method: "POST",
      body: JSON.stringify({ quote, text }),
    }),
  adminReviewResolveComment: (id: number, commentId: string, resolved: boolean) =>
    request<EditorPage>(
      `/api/admin/pages/${id}/review/comments/${encodeURIComponent(commentId)}/${resolved ? "resolve" : "reopen"}`,
      { method: "POST" },
    ),
  adminReviewDeleteComment: (id: number, commentId: string) =>
    request<EditorPage>(`/api/admin/pages/${id}/review/comments/${encodeURIComponent(commentId)}`, {
      method: "DELETE",
    }),
  adminReviewWithdraw: (id: number) =>
    request<EditorPage>(`/api/admin/pages/${id}/review/withdraw`, { method: "POST" }),
  adminReviewDiscard: (id: number) =>
    request<EditorPage>(`/api/admin/pages/${id}/review/discard`, { method: "POST" }),

  adminProjectSync: (slug: string) =>
    request<{ source: ProjectSource | null; runs: SyncRun[] }>(`/api/admin/projects/${encodeURIComponent(slug)}/sync`),
  adminImportPreview: (file: File, target: ImportTarget) =>
    upload<ImportSummary>(`/api/admin/import/preview?${new URLSearchParams(target).toString()}`, file),
  adminImport: (file: File, target: ImportTarget) =>
    upload<ImportSummary>(
      `/api/admin/import?${new URLSearchParams({ ...target, filename: file.name }).toString()}`,
      file,
    ),
  adminImportGitPreview: (source: GitImportSource, target: ImportTarget) =>
    request<ImportSummary>(`/api/admin/import/git/preview?${new URLSearchParams(target).toString()}`, {
      method: "POST",
      body: JSON.stringify(source),
    }),
  adminImportGit: (source: GitImportSource, target: ImportTarget) =>
    request<ImportSummary>(`/api/admin/import/git?${new URLSearchParams(target).toString()}`, {
      method: "POST",
      body: JSON.stringify(source),
    }),
  adminBulkPages: (
    action: BulkAction,
    pageIds: number[],
    categoryId?: number,
    properties?: { meta: Partial<Omit<PageMeta, "status">> & { status?: PageStatus | "" }; add_tags: string[] },
  ) =>
    request<{ done: number[]; skipped: { id: number; reason: string }[] }>("/api/admin/pages/bulk", {
      method: "POST",
      body: JSON.stringify({ action, page_ids: pageIds, category_id: categoryId ?? null, ...properties }),
    }),
  adminReplacePreview: (projectId: number, query: ReplaceQuery) =>
    request<ReplacePreview>(`/api/admin/projects/${projectId}/replace/preview`, {
      method: "POST",
      body: JSON.stringify(query),
    }),
  adminReplace: (projectId: number, query: ReplaceQuery, pages: Record<number, string>) =>
    request<ReplaceResult>(`/api/admin/projects/${projectId}/replace`, {
      method: "POST",
      body: JSON.stringify({ ...query, pages }),
    }),
  adminSetPageMeta: (pageId: number, meta: Required<PageMeta>) =>
    request<{ meta: PageMeta }>(`/api/admin/pages/${pageId}/meta`, { method: "PUT", body: JSON.stringify(meta) }),
  adminGetRedirects: () => request<{ redirects: Redirect[] }>("/api/admin/redirects"),
  adminSetRedirects: (redirects: Redirect[]) =>
    request<{ redirects: Redirect[] }>("/api/admin/redirects", { method: "PUT", body: JSON.stringify({ redirects }) }),
  adminGetSearchSettings: () => request<SearchSettings>("/api/admin/search-settings"),
  adminSetSearchSettings: (settings: SearchSettings) =>
    request<SearchSettings>("/api/admin/search-settings", { method: "PUT", body: JSON.stringify(settings) }),
  adminSearchStats: () => request<SearchStats>("/api/admin/search-stats"),
  adminClearSearchStats: () => request<{ cleared: number }>("/api/admin/search-stats", { method: "DELETE" }),
  adminPageSchedule: (pageId: number) =>
    request<{ schedule: PageSchedule | null }>(`/api/admin/pages/${pageId}/schedule`),
  adminSetPageSchedule: (pageId: number, publishAt: string) =>
    request<{ schedule: PageSchedule }>(`/api/admin/pages/${pageId}/schedule`, {
      method: "PUT",
      body: JSON.stringify({ publish_at: publishAt }),
    }),
  adminCancelPageSchedule: (pageId: number) =>
    request<{ cancelled: boolean }>(`/api/admin/pages/${pageId}/schedule`, { method: "DELETE" }),
  adminLogCsvUrl: () => "/api/admin/log.csv",
  adminMaintenance: (on: boolean, note: string) =>
    request<Maintenance>("/api/admin/maintenance", { method: "PUT", body: JSON.stringify({ on, note }) }),
  adminWebhooks: () => request<Webhooks>("/api/admin/webhooks"),
  adminTestWebhook: (index: number) =>
    request<{ ok: boolean; answer: string }>(`/api/admin/webhooks/${index}/test`, { method: "POST" }),
  adminPageViews: (days: number) => request<PageViews>(`/api/admin/page-views?days=${days}`),
  adminSetProjectPassword: (id: number, password: string) =>
    request<{ has_password: boolean }>(`/api/admin/projects/${id}/password`, {
      method: "PUT",
      body: JSON.stringify({ password }),
    }),
  ownSessions: () => request<{ sessions: OwnSession[] }>("/api/auth/sessions"),
  /** `id` "others" ends all but this one. */
  endOwnSession: (id: string) =>
    request<{ sessions: OwnSession[] }>(`/api/auth/sessions/${encodeURIComponent(id)}`, { method: "DELETE" }),
  publicOpenProject: (slug: string, password: string) =>
    request<{ ok: boolean }>(`/api/public/projects/${encodeURIComponent(slug)}/open`, {
      method: "POST",
      body: JSON.stringify({ password }),
    }),
  publicPageView: (project: string, page: string, language: string) =>
    request<{ counted: boolean }>("/api/public/page-view", {
      method: "POST",
      keepalive: true,
      body: JSON.stringify({ project, page, language }),
    }),
  adminLog: (limit = 100, before?: number) =>
    request<{ entries: AdminLogEntry[] }>(`/api/admin/log?limit=${limit}${before ? `&before=${before}` : ""}`),
  /** Pages by title for the command palette, drafts included. */
  adminFindPages: (q: string) => request<{ pages: FoundPage[] }>(`/api/admin/find?q=${encodeURIComponent(q)}`),
  adminActivity: (limit = 50) => request<{ entries: ActivityEntry[] }>(`/api/admin/activity?limit=${limit}`),
  adminReviewDue: () => request<{ pages: ReviewDuePage[]; count: number }>("/api/admin/review-due"),
  adminSearchGaps: () =>
    request<{ enabled: boolean; gaps: SearchGap[]; can_draft?: boolean }>("/api/admin/search-gaps"),
  adminDraftFromGap: (query: string, projectSlug: string, language: string) =>
    request<{ title: string; markdown: string; sources: { title: string; project_slug: string; page_slug: string }[] }>(
      "/api/admin/search-gaps/draft",
      { method: "POST", body: JSON.stringify({ query, project_slug: projectSlug, language }) },
    ),
  adminTranslationDraft: (title: string, markdown: string, source: string, target: string, projectSlug: string) =>
    request<{ title: string; markdown: string; missing_code: number }>("/api/admin/translation-draft", {
      method: "POST",
      body: JSON.stringify({
        title,
        markdown,
        source_language: source,
        target_language: target,
        project_slug: projectSlug,
      }),
    }),
  adminWritingHelp: (text: string, action: WritingAction, projectSlug: string, language: string) =>
    request<{ text: string }>("/api/admin/writing-help", {
      method: "POST",
      body: JSON.stringify({ text, action, project_slug: projectSlug, language }),
    }),
  adminForgetSearchGap: (id: number) =>
    request<{ cleared: number }>(`/api/admin/search-gaps/${id}`, { method: "DELETE" }),
  adminClearSearchGaps: () => request<{ cleared: number }>("/api/admin/search-gaps", { method: "DELETE" }),

  adminListPreviewLinks: (id: number) =>
    request<{ links: PreviewLink[]; max_links: number; max_days: number; default_days: number }>(
      `/api/admin/pages/${id}/preview-links`,
    ),
  /** The one and only time the token is readable -- it is stored hashed, so
   *  a link that isn't copied now has to be made again. */
  adminCreatePreviewLink: (id: number, days: number) =>
    request<{ token: string; url_path: string; expires_at: string }>(`/api/admin/pages/${id}/preview-links`, {
      method: "POST",
      body: JSON.stringify({ days }),
    }),
  adminRevokePreviewLink: (linkId: number) =>
    request(`/api/admin/preview-links/${linkId}`, { method: "DELETE" }),

  adminMovePage: (id: number, direction: -1 | 1) =>
    request(`/api/admin/pages/${id}/move?direction=${direction}`, { method: "POST" }),
  adminDeletePage: (id: number) => request(`/api/admin/pages/${id}`, { method: "DELETE" }),

  // Admin: page history -- the content repo's own log for this page's file.
  // Read-only, bar the restore, which ADDS a commit and never rewrites one.
  adminPageHistory: (id: number, limit?: number) =>
    request<PageHistory>(`/api/admin/pages/${id}/history${limit ? `?limit=${limit}` : ""}`),
  adminPageVersion: (id: number, sha: string) =>
    request<PageVersion>(`/api/admin/pages/${id}/history/${encodeURIComponent(sha)}`),
  /** Answers with the page's id and slug like every other page write, since a
   *  restore goes through the same save-commit-reindex path. */
  adminRestorePage: (id: number, sha: string) =>
    request<{ ok: boolean; id: number; slug: string; sha: string }>(
      `/api/admin/pages/${id}/restore/${encodeURIComponent(sha)}`,
      { method: "POST" },
    ),

  // Admin: image assets -- keyed by project slug, not id (an asset is a
  // plain file in the project's directory, it has no database row).
  //
  // `version` is which documentation version the images belong to -- assets/
  // sits inside the version directory. Omitted means "the writable one",
  // which is what an unversioned project and the ordinary editing case both
  // want. The editor passes the version it is actually showing, so an upload
  // aimed at a frozen one is refused with the endpoint's own 403 rather than
  // landing in `current` and being reported as saved.
  adminListAssets: (projectSlug: string, version?: string) =>
    request<{ assets: Asset[] }>(
      `/api/admin/projects/${encodeURIComponent(projectSlug)}/assets${
        version ? `?version=${encodeURIComponent(version)}` : ""
      }`,
    ),
  /** The file's own `name` is what it will be CALLED in the repo -- the
   *  server slugifies the stem and de-duplicates it. A pasted screenshot has
   *  no name of its own, so the editor gives it one before it gets here (see
   *  pastedImageName in AdminApp). */
  adminUploadAsset: async (projectSlug: string, file: File, version?: string) =>
    upload<Asset>(
      `/api/admin/projects/${encodeURIComponent(projectSlug)}/assets?filename=${encodeURIComponent(file.name)}${
        version ? `&version=${encodeURIComponent(version)}` : ""
      }`,
      await shrinkImage(file),
    ),
  adminDeleteAsset: (projectSlug: string, filename: string) =>
    request(`/api/admin/projects/${encodeURIComponent(projectSlug)}/assets/${encodeURIComponent(filename)}`, {
      method: "DELETE",
    }),

  // Admin: site branding -- instance-level, not keyed by anything
  // Admin: accounts. Every route here is admin-only, enforced in the
  // middleware by path prefix rather than per endpoint.
  adminListUsers: () =>
    request<{ users: User[]; roles: Role[]; me: string; min_password_length: number }>("/api/admin/users"),
  adminCreateUser: (username: string, password: string, role: Role) =>
    request<User>("/api/admin/users", {
      method: "POST",
      body: JSON.stringify({ username, password, role }),
    }),
  adminSetUserRole: (username: string, role: Role) =>
    request<User>(`/api/admin/users/${encodeURIComponent(username)}/role`, {
      method: "PUT",
      body: JSON.stringify({ role }),
    }),
  adminSetUserProjects: (username: string, projects: Record<string, ProjectRole>) =>
    request<{ username: string; projects: Record<string, ProjectRole> }>(
      `/api/admin/users/${encodeURIComponent(username)}/projects`,
      { method: "PUT", body: JSON.stringify({ projects }) },
    ),
  adminSetUserPassword: (username: string, password: string) =>
    request<{ ok: boolean; sessions_ended: number }>(
      `/api/admin/users/${encodeURIComponent(username)}/password`,
      { method: "PUT", body: JSON.stringify({ password }) },
    ),
  adminResetUserMfa: (username: string) =>
    request<{ ok: boolean; sessions_ended: number }>(
      `/api/admin/users/${encodeURIComponent(username)}/mfa/reset`,
      { method: "POST" },
    ),
  adminDeleteUser: (username: string) =>
    request<{ ok: boolean; sessions_ended: number }>(`/api/admin/users/${encodeURIComponent(username)}`, {
      method: "DELETE",
    }),

  adminDiagnostics: () => request<Diagnostics>("/api/admin/diagnostics"),
  adminUpdateCheck: () => request<UpdateCheck>("/api/admin/update-check"),
  adminExportSummary: () => request<ExportSummary>("/api/admin/export/summary"),
  /** The export is a plain browser download rather than a fetch: the archive
   *  is as big as the documentation is, and pulling one into a Blob just to
   *  hand it back to the browser doubles it through memory for nothing. */
  adminExportUrl: () => "/api/admin/export",
  adminStaticExportUrl: () => "/api/admin/export/static",

  adminGetSite: () => request<SiteBranding>("/api/admin/site"),
  adminUpdateSite: (data: {
    name: string;
    name_i18n: LocalizedText;
    tagline: string;
    tagline_i18n: LocalizedText;
    logo: string;
    logo_dark: string;
    favicon: string;
    accent: string;
    footer_text: string;
    footer_text_i18n: LocalizedText;
    footer_links: FooterLink[];
    powered_by: boolean;
    announcement: SiteAnnouncement;
    appearance: SiteAppearance;
    custom_css: string;
    analytics: SiteAnalytics;
    pdf: SitePdf;
  }) => request<SiteBranding>("/api/admin/site", { method: "PUT", body: JSON.stringify(data) }),
  adminUploadSiteAsset: (file: File) =>
    upload<SiteAsset>(`/api/admin/site/assets?filename=${encodeURIComponent(file.name)}`, file),

  // Admin: API tokens -- the credentials handed to an AI assistant for the
  // MCP endpoint. Session-only, like every other /api/admin route: a token
  // can never be used to create another token.
  adminListTokens: () => request<{ tokens: ApiToken[]; max_tokens: number }>("/api/admin/tokens"),
  adminCreateToken: (name: string, scope: string, expiresAt: string, project = "") =>
    request<CreatedApiToken>("/api/admin/tokens", {
      method: "POST",
      body: JSON.stringify({ name, scope, expires_at: expiresAt, project }),
    }),
  adminRevokeToken: (id: number) => request(`/api/admin/tokens/${id}`, { method: "DELETE" }),

  // Admin: documentation versions -- keyed by project slug, like assets: a
  // version is a directory in the content repo, it has no database row.
  adminListVersions: (projectSlug: string) =>
    request<AdminVersions>(`/api/admin/projects/${encodeURIComponent(projectSlug)}/versions`),
  adminFreezeVersion: (projectSlug: string, id: string, label: string) =>
    request<AdminVersions & { id: string; label: string; first_freeze: boolean }>(
      `/api/admin/projects/${encodeURIComponent(projectSlug)}/versions`,
      { method: "POST", body: JSON.stringify({ id, label }) },
    ),
  adminDeleteVersion: (projectSlug: string, versionId: string) =>
    request<AdminVersions>(
      `/api/admin/projects/${encodeURIComponent(projectSlug)}/versions/${encodeURIComponent(versionId)}`,
      { method: "DELETE" },
    ),

  // Public
  publicGetSite: () => request<SiteBranding>("/api/public/site"),
  publicListProjects: (lang?: string) => request<{ projects: Project[] }>(`/api/public/projects${contentQuery(lang)}`),
  publicGetProject: (slug: string, lang?: string, version?: string) =>
    request<{ project: Project; categories: Category[]; versions: VersionInfo | null }>(
      `/api/public/projects/${slug}${contentQuery(lang, version)}`,
    ),
  publicGetProjectNav: (slug: string, lang?: string, version?: string) =>
    request<ProjectNav>(`/api/public/projects/${encodeURIComponent(slug)}/nav${contentQuery(lang, version)}`),
  publicGetCategory: (projectSlug: string, categorySlug: string, lang?: string, version?: string) =>
    request<{ project: Project; category: Category; pages: PageSummary[]; versions: VersionInfo | null }>(
      `/api/public/projects/${projectSlug}/categories/${categorySlug}${contentQuery(lang, version)}`,
    ),
  /** Anonymous, and answered without any counts -- showing a reader the
   *  running score would turn the question into a poll. `id` and `key`
   *  (absent with FEEDBACK_COMMENTS=off) let this browser add a note. */
  publicFeedback: (body: {
    project: string;
    page: string;
    helpful: boolean;
    language?: string;
    version?: string;
  }) =>
    request<{ recorded: boolean; id?: number; key?: string }>("/api/public/feedback", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  publicFeedbackComment: (body: { id: number; key: string; comment: string }) =>
    request<{ recorded: boolean }>("/api/public/feedback/comment", { method: "POST", body: JSON.stringify(body) }),

  adminFeedbackComments: (project?: string, page?: string) => {
    const params = new URLSearchParams();
    if (project) params.set("project", project);
    if (page) params.set("page", page);
    const query = params.toString();
    return request<{ comments: FeedbackComment[] }>(`/api/admin/feedback/comments${query ? `?${query}` : ""}`);
  },

  adminFeedback: (project?: string) =>
    request<{ pages: FeedbackSummary[] }>(`/api/admin/feedback${project ? `?project=${encodeURIComponent(project)}` : ""}`),

  adminQualityOverview: () =>
    request<{ projects: ({ slug: string; name: string } & QualitySummary)[] }>("/api/admin/quality"),
  adminQuality: (project: string) => request<QualityReport>(`/api/admin/quality?project=${encodeURIComponent(project)}`),
  adminFixLink: (pageId: number, target: string, replacement: string) =>
    request(`/api/admin/pages/${pageId}/fix-link`, { method: "POST", body: JSON.stringify({ target, replacement }) }),
  adminPageLinks: (ids: number[]) => request<{ pages: LinkingPage[] }>(`/api/admin/page-links?ids=${ids.join(",")}`),
  adminGetWritingRules: () => request<{ rules: Record<string, string> }>("/api/admin/writing-rules"),
  adminSetWritingRules: (rules: Record<string, string>) =>
    request<{ rules: Record<string, string> }>("/api/admin/writing-rules", {
      method: "PUT",
      body: JSON.stringify({ rules }),
    }),

  adminClearFeedback: (projectSlug: string, pageSlug: string) =>
    request<{ cleared: number }>(
      `/api/admin/feedback/${encodeURIComponent(projectSlug)}/${encodeURIComponent(pageSlug)}`,
      { method: "DELETE" },
    ),

  publicChat: (question: string, lang: string, project: string, version: string) =>
    request<ChatAnswer>(`/api/public/chat${contentQuery(lang)}`, {
      method: "POST",
      body: JSON.stringify({ question, project, version }),
    }),

  publicPreview: (token: string) => request<PreviewData>(`/api/public/preview/${encodeURIComponent(token)}`),

  publicGetPage: (projectSlug: string, pageSlug: string, lang?: string, version?: string) =>
    request<{
      project: Project;
      category: Category;
      page: Page & { fallback: boolean };
      /** Pixels of the images in the page, by the path as written there. */
      image_sizes: Record<string, [number, number]>;
      versions: VersionInfo | null;
      /** YYYY-MM-DD: when this page's FILE last changed in the content repo,
       *  or "" when that isn't knowable (no content repo, nothing committed
       *  yet) -- in which case the page shows no such line at all. Comes from
       *  git rather than from `page.updated_at`, which is an index column and
       *  moves whenever the index is rebuilt. This is the ONLY thing about
       *  the history the public side is told: no author, no message, no
       *  commits. */
      last_updated: string;
    }>(`/api/public/projects/${projectSlug}/pages/${pageSlug}${contentQuery(lang, version)}`),
  /** `project`+`version` scope the search to the docs the reader is standing
   *  in; without them it covers each project's default version. */
  publicGetBook: (projectSlug: string, lang?: string, version?: string, category?: string) => {
    const params = new URLSearchParams();
    if (lang) params.set("lang", lang);
    if (version) params.set("version", version);
    if (category) params.set("category", category);
    const query = params.toString();
    return request<Book>(`/api/public/projects/${encodeURIComponent(projectSlug)}/book${query ? `?${query}` : ""}`);
  },
  publicGlossary: (projectSlug: string, lang?: string, version?: string) =>
    request<{ terms: { term: string; definition: string }[] }>(
      `/api/public/projects/${encodeURIComponent(projectSlug)}/glossary${contentQuery(lang, version)}`,
    ),
  adminGetGlossary: (project: string, version: string) =>
    request<{ text: string; frozen: boolean }>(
      `/api/admin/glossary?project=${encodeURIComponent(project)}&version=${encodeURIComponent(version)}`,
    ),
  adminWriteGlossary: (data: { project: string; version: string; text: string }) =>
    request<{ ok: boolean }>("/api/admin/glossary", { method: "PUT", body: JSON.stringify(data) }),
  /** A download link, not a fetch: the browser saves the file itself. */
  publicProjectExportUrl: (projectSlug: string, kind: "epub" | "markdown" | "word" | "html", lang?: string, version?: string) => {
    const params = new URLSearchParams();
    if (lang) params.set("lang", lang);
    if (version) params.set("version", version);
    const query = params.toString();
    return `/api/public/projects/${encodeURIComponent(projectSlug)}/export/${kind}${query ? `?${query}` : ""}`;
  },
  changelog: (lang?: string, project?: string) => {
    const params = new URLSearchParams();
    if (lang) params.set("lang", lang);
    if (project) params.set("project", project);
    const query = params.toString();
    return request<{ entries: ChangelogEntry[] }>(`/api/public/changelog${query ? `?${query}` : ""}`);
  },
  /** `record`: count this search for the gaps radar if it finds nothing --
   *  the results page only, never search-as-you-type (backend
   *  services/search_gaps.py). */
  search: (q: string, lang?: string, project?: string, version?: string, record = false, offset = 0) => {
    const scope = (project ? `&project=${encodeURIComponent(project)}` : "") + (record ? "&record=true" : "") + (offset ? `&offset=${offset}` : "");
    // `corrected`: the query that was actually searched, when a word in it
    // was misspelled (see backend services/search_suggest.py).
    // `terms`: what to mark in the snippets, synonyms included.
    return request<{ results: SearchResult[]; corrected?: string | null; terms?: string[]; more?: boolean }>(
      `/api/public/search?q=${encodeURIComponent(q)}${contentQuery(lang, version).replace("?", "&")}${scope}`,
    );
  },
  /** A hit of the quick search was opened: these words worked. Never
   *  awaited -- counting must not hold anybody up. */
  searchPicked: (q: string, lang: string, project?: string) =>
    request<{ counted: boolean }>("/api/public/search/picked", {
      method: "POST",
      body: JSON.stringify({ q, language: lang, project: project ?? "" }),
    }).catch(() => ({ counted: false })),
  popularSearches: (lang?: string) => request<{ queries: string[] }>(`/api/public/search/popular${contentQuery(lang)}`),
  publicIndex: (lang?: string, project?: string) => {
    const query = contentQuery(lang);
    const scope = project ? `${query ? "&" : "?"}project=${encodeURIComponent(project)}` : "";
    return request<{ pages: IndexEntry[] }>(`/api/public/index${query}${scope}`);
  },
  publicRelated: (project: string, page: string, lang?: string, version?: string) =>
    request<{ related: PageRef[]; linked_from: PageRef[] }>(
      `/api/public/projects/${encodeURIComponent(project)}/pages/${encodeURIComponent(page)}/related${contentQuery(lang, version)}`,
    ),
};

export { ApiError };
