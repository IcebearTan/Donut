export interface UserProfile {
  id: string
  display_name: string
  avatar_emoji: string
  avatar_url?: string
  assistant_name: string
  assistant_emoji?: string
  assistant_avatar_url?: string
  email?: string | null
  role?: string
}

export interface FocusOcrCandidate {
  title: string
  urgency: 'must' | 'soon' | 'plan'
  tag: string
  tag_color: string
  countdown: string
  deadline: string
  progress: string
}

export interface PersonaPreset {
  id: string
  label: string
  desc: string
  soul: string
}

export interface PersonaData {
  assistant_name: string
  assistant_emoji: string
  assistant_avatar_url?: string
  soul_md: string
  user_md: string
  presets: PersonaPreset[]
}

export interface CompanionConnectionItem {
  id: string
  label: string
  online: boolean
}

export interface CompanionActivityItem {
  id: string
  kind: 'tool' | 'chat' | 'persona' | 'briefing' | 'artifact' | 'project' | string
  text: string
  at: number
}

export interface CompanionRoutineItem {
  id: string
  name: string
  source: 'cron' | 'briefings'
  enabled: boolean
  status: 'active' | 'paused' | 'error'
  schedule_label: string
  last_run_at?: number | null
  next_run_at?: number | null
  last_status?: string | null
  last_error?: string | null
}

export interface CompanionOutputItem {
  id: string
  kind: 'briefing' | 'artifact' | 'project_memory'
  title: string
  subtitle: string
  at: number
  issue_id?: string
  url?: string
  ext?: string
  project_id?: string
}

export interface SkillItem {
  id: string
  name: string
  description: string
  updated_at: number
  size?: number
}

export interface SkillDetail extends SkillItem {
  content: string
}

export interface ToolScriptItem {
  name: string
  size: number
  updated_at: number
}

export type CronSchedule =
  | { kind: 'cron'; expr: string; tz?: string }
  | { kind: 'every'; everyMs: number; anchorMs?: number }
  | { kind: 'at'; at: string }

export type CronNotifyMode = 'auto' | 'banner' | 'chat' | 'both' | 'silent'

export interface PortalNotificationItem {
  id: string
  kind: string
  title: string
  body: string
  level: 'info' | 'success' | 'warning' | string
  source: string
  action_route: string
  action_label: string
  meta?: Record<string, unknown>
  dismissed_at?: number | null
  created_at: number
}

export type PortalRealtimeEvent =
  | { type: 'connected' }
  | { type: 'banner'; notification: PortalNotificationItem }
  | { type: 'banner_dismissed'; id: string }
  | { type: 'banner_dismissed_all' }
  | { type: 'chat_message'; session_id: string; message: ChatMessage; title?: string }

export interface CronJobItem {
  id: string
  name: string
  description: string
  enabled: boolean
  is_system: boolean
  agent_id: string
  schedule: CronSchedule
  message: string
  payload_kind: string
  session_target: string
  delete_after_run: boolean
  notify_mode?: CronNotifyMode
  created_at?: number | null
  updated_at?: number | null
  next_run_at?: number | null
  last_run_at?: number | null
  last_status?: string | null
  last_duration_ms?: number | null
  last_error?: string | null
  delivery_warning?: string | null
  consecutive_errors: number
}

export interface CronSchedulerStatus {
  enabled: boolean
  triggers_enabled: boolean
  next_wake_at?: number | null
}

export interface CronRunEntry {
  id: string
  job_id: string
  job_name: string
  ts?: number | null
  run_at?: number | null
  duration_ms?: number | null
  status: string
  summary: string
  error?: string | null
  model?: string | null
  provider?: string | null
  next_run_at?: number | null
}

export interface ReimbursementAttachment {
  path: string
  name: string
  url: string
  ext: string
}

export interface ReimbursementItem {
  row_index: number
  fingerprint: string
  spend_date: string
  month: string
  title: string
  platform: string
  amount: number
  has_invoice: string
  has_order: string
  has_payment: string
  material_status: string
  claim_status: string
  note: string
  attachment_path: string
  attachments: ReimbursementAttachment[]
}

export interface ReimbursementListResponse {
  ledger_path: string
  items: ReimbursementItem[]
  summary: {
    total_count: number
    active_total: number
    pending_submit_total: number
    pending_submit_count: number
    in_flight_total: number
    in_flight_count: number
    settled_total: number
    settled_count: number
    cancelled_count: number
  }
  facets: {
    months: string[]
    platforms: string[]
    claim_statuses: string[]
    material_statuses: string[]
    doc_checks: string[]
  }
}

export type FocusUrgency = 'must' | 'soon' | 'plan'
export type FocusTagColor = 'slate' | 'blue' | 'emerald' | 'amber' | 'rose' | 'violet'

export interface FocusExternalLink {
  id: string
  label: string
  url: string
}

export interface FocusItem {
  id: string
  title: string
  urgency: FocusUrgency
  tag: string
  tag_color: FocusTagColor
  countdown: string
  progress: string
  source_url: string
  done: boolean
  created_at: number
  updated_at: number
}

export interface FocusState {
  updated_at: number
  external_links: FocusExternalLink[]
  items: FocusItem[]
  summary: {
    total: number
    done: number
    remaining: number
    must: number
    soon: number
    plan: number
  }
}

export interface WorkbenchModuleItem {
  id: string
  kind: 'core' | 'builtin' | 'template' | 'html'
  template?: 'checklist' | 'table' | 'cards' | 'markdown' | null
  name: string
  description: string
  icon: string
  enabled: boolean
  removable: boolean
  permissions?: string[]
  order?: number
}

export interface WorkbenchModulesResponse {
  core: WorkbenchModuleItem[]
  modules: WorkbenchModuleItem[]
}

export interface MicroAppDetailResponse {
  app: WorkbenchModuleItem
  data: Record<string, unknown>
}

export interface MicroAppHtmlResponse {
  app: WorkbenchModuleItem
  html: string
  data: Record<string, unknown>
}

export interface VaultFileItem {
  scope: 'inbox' | 'artifacts' | 'archive'
  path: string
  name: string
  ext: string
  size: number
  updated_at: number
  url: string
}

export interface VaultFolderItem {
  scope: 'inbox' | 'artifacts' | 'archive'
  path: string
  name: string
  file_count: number
  size: number
  updated_at: number
}

export interface VaultBrowseResponse {
  scope: 'inbox' | 'artifacts' | 'archive'
  dir: string
  breadcrumbs: Array<{ name: string; dir: string }>
  folders: VaultFolderItem[]
  files: VaultFileItem[]
  summary: {
    counts: Record<'inbox' | 'artifacts' | 'archive', number>
    total_files: number
    total_size: number
    archive_categories: Array<{ name: string; path: string; file_count: number; size: number }>
  }
}

export interface VaultPaginationMeta {
  page: number
  page_size: number
  total_files: number
  total_folders: number
  total_pages: number
  has_prev: boolean
  has_next: boolean
}

export interface VaultPageResponse {
  folders: VaultFolderItem[]
  files: VaultFileItem[]
  breadcrumbs: Array<{ name: string; scope: 'inbox' | 'artifacts' | 'archive' | null; dir: string }>
  summary: VaultBrowseResponse['summary']
  pagination: VaultPaginationMeta
}

export interface ActiveRunSnapshot {
  session_id: string
  user_message_id: string
  assistant_message_id: string
  title: string
  started_at: number
  content: string
  thinking: string
  tools: ToolCallItem[]
  finished: boolean
  error?: string | null
}

export interface VaultFilesResponse {
  inbox: VaultFileItem[]
  artifacts: VaultFileItem[]
  archive: VaultFileItem[]
  archive_folders?: string[]
  total_size?: number
}

export interface ActivityDayItem {
  date: string
  turns: number
  tasks: number
  score: number
  level: 0 | 1 | 2 | 3 | 4
  topics: string[]
}

export interface AnnualActivityResponse {
  year: number
  today: string
  available_years: number[]
  summary: {
    year_turns: number
    year_tasks: number
    active_days: number
    current_streak: number
    longest_streak: number
    companion_days: number
    total_sessions: number
    projects_count: number
    skills_count: number
    vault_files_count: number
  }
  days: Record<string, ActivityDayItem>
}

export interface UploadedAttachment {
  id: string
  name: string
  url: string
  is_image: boolean
  size: number
  ext: string
}

export interface ApiBalanceStatus {
  provider: string
  currency: string
  total_balance: number
  granted_balance: number
  topped_up_balance: number
  is_available: boolean
  threshold: number
  is_low: boolean
  checked_at: number
  topup_url?: string
}

export interface CompanionStatus {
  gateway_online: boolean
  model_label: string
  connections: CompanionConnectionItem[]
  stats: {
    today_turns: number
    total_sessions: number
    last_active_at: number | null
    projects_count?: number
    skills_count?: number
    vault_files_count?: number
  }
  skills?: SkillItem[]
  routines?: CompanionRoutineItem[]
  outputs?: CompanionOutputItem[]
  activities: CompanionActivityItem[]
  api_balance?: ApiBalanceStatus | null
}

export interface ProjectItem {
  id: string
  slug: string
  name: string
  emoji: string
  summary: string
  session_count: number
  created_at: number
  updated_at: number
}

export interface ProjectDetail extends ProjectItem {
  brief_md: string
  memory_md: string
  memory_updated_at?: number | null
}

export interface LoginHintUser {
  id: string
  display_name: string
  avatar_emoji: string
}

export interface PortalAppItem {
  id: string
  name: string
  shortName: string
  emoji: string
  description: string
  type: 'internal' | 'link'
  path: string
  badge?: string
}

export interface ChatSession {
  id: string
  title: string
  space_type: string
  project_id?: string | null
  is_main?: number
  context_gen?: number
  compacted_at?: number | null
  created_at: number
  updated_at: number
}

export interface CompactSessionResponse {
  ok: boolean
  session_id: string
  context_gen: number
  compacted_at: number
  summary: string
  memory_target: string
}

export interface PomodoroSettings {
  focus_minutes: number
  short_break_minutes: number
  long_break_minutes: number
  long_break_interval: number
  daily_goal: number
  sound_enabled: boolean
  wake_lock_enabled: boolean
}

export interface PomodoroSession {
  id: string
  client_id?: string
  date: string
  started_at: number
  completed_at: number
  duration_minutes: number
  tag: string
  note: string
}

export interface PomodoroWeeklyPoint {
  date: string
  label: string
  short_date: string
  tomatoes: number
  minutes: number
  is_today: boolean
}

export interface PomodoroSummary {
  today_tomatoes: number
  today_minutes: number
  daily_goal: number
  total_tomatoes: number
  total_minutes: number
  streak_days: number
  best_day_tomatoes: number
}

export interface PomodoroState {
  updated_at: number
  today: string
  settings: PomodoroSettings
  summary: PomodoroSummary
  weekly: PomodoroWeeklyPoint[]
  today_sessions: PomodoroSession[]
  recent_sessions: PomodoroSession[]
  tags: string[]
}

export interface ToolCallItem {
  id: string
  name: string
  status: 'running' | 'done' | string
}

export interface ChatBriefingMeta {
  issue_id: string
  stream_id: string
  stream_name: string
  cadence: BriefingCadence | string
  title: string
  period_label: string
  summary: string
  metrics?: BriefingMetric[]
  file_rel?: string
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  thinking?: string
  tools?: ToolCallItem[]
  images?: string[]
  usage?: {
    input_tokens?: number
    output_tokens?: number
    total_tokens?: number
    elapsed_ms?: number
    input_tokens_details?: { cached_tokens?: number }
    source?: string
    notify_title?: string
    briefing?: ChatBriefingMeta
  }
  created_at: number
  streaming?: boolean
  startedAt?: number
  deliveryStatus?: 'sending' | 'delivered' | 'failed'
}

// ---------------------------------------------------------------------------
// 时光简报 (Briefings) — official built-in plugin
// ---------------------------------------------------------------------------

export type BriefingCadence = 'daily' | 'weekly' | 'monthly' | 'yearly' | 'custom'
export type BriefingTone = 'warm' | 'crisp' | 'editorial'
export type BriefingLength = 'concise' | 'detailed'

export interface BriefingMetric {
  label: string
  value: string
}

export interface BriefingSectionToggle {
  id: string
  enabled: boolean
}

export interface BriefingSectionCatalogItem {
  id: string
  label: string
  desc: string
  kind: 'local' | 'external'
}

export interface BriefingSettings {
  default_city: string
  default_deliver_chat_card: boolean
  default_deliver_banner: boolean
}

export type BriefingCapsuleSource = 'focus' | 'ledger' | 'pomodoro' | 'prev_briefings' | 'sources' | 'ai'

export interface BriefingCapsuleSlot {
  id: string
  label: string
  source: BriefingCapsuleSource
  hint: string
}

export interface BriefingMetricsConfig {
  max_count: number
  slots: BriefingCapsuleSlot[]
}

export type SourceAdapterType = 'arxiv' | 'rss'

export interface SourceItem {
  id: string
  name: string
  adapter: SourceAdapterType
  enabled: boolean
  config: {
    categories?: string[]
    keywords?: string[]
    raw_query?: string
    max_results?: number
    sort_by?: string
    url?: string
  }
  max_items_per_fetch: number
  seen_count?: number
  created_at?: number
  updated_at?: number
}

export interface NormalizedFeedItem {
  source_id: string
  source_name: string
  adapter: SourceAdapterType | string
  fingerprint: string
  title: string
  authors: string[]
  published_at: string
  url: string
  pdf_url: string
  summary: string
}

export interface SourceUpsertInput {
  id?: string
  name: string
  adapter: SourceAdapterType
  enabled?: boolean
  config: Record<string, unknown>
  max_items_per_fetch?: number
}

export interface BriefingStream {
  id: string
  name: string
  cadence: BriefingCadence
  enabled: boolean
  schedule_time: string
  weekday: number
  monthday: number
  month: number
  cron_expr: string
  cron_job_id?: string
  sections: BriefingSectionToggle[]
  metrics_config?: BriefingMetricsConfig
  source_ids?: string[]
  skip_if_empty?: boolean
  weather_city: string
  news_topics: string[]
  custom_prompt: string
  tone: BriefingTone
  length: BriefingLength
  deliver_chat_card: boolean
  deliver_banner: boolean
  created_at?: number
  updated_at?: number
}

export interface BriefingTemplate {
  id: string
  name: string
  description: string
  cadence: BriefingCadence
  schedule_time: string
  weekday: number
  monthday: number
  month: number
  sections: BriefingSectionToggle[]
  metrics_config?: BriefingMetricsConfig
  tone: BriefingTone
  length: BriefingLength
  deliver_chat_card: boolean
  deliver_banner: boolean
}

export interface BriefingIssueMeta {
  id: string
  stream_id: string
  stream_name: string
  cadence: BriefingCadence | string
  title: string
  period_label: string
  summary: string
  metrics: BriefingMetric[]
  file_rel: string
  starred: boolean
  created_at: number
}

export interface BriefingIssueDetail extends BriefingIssueMeta {
  content: string
}

export interface BriefingsState {
  updated_at: number
  settings: BriefingSettings
  streams: BriefingStream[]
  issues: BriefingIssueMeta[]
  section_catalog: BriefingSectionCatalogItem[]
  templates: BriefingTemplate[]
  max_stream_capsules?: number
  max_stream_sources?: number
}

export type StreamEvent =
  | { type: 'meta'; user_message_id: string; assistant_message_id: string; title: string; delivered_at?: number }
  | { type: 'snapshot'; run: ActiveRunSnapshot }
  | { type: 'idle' }
  | { type: 'heartbeat'; elapsed_ms: number }
  | { type: 'thinking'; delta: string }
  | { type: 'tool'; id: string; name: string; status: string }
  | { type: 'delta'; text: string }
  | { type: 'title'; title: string }
  | { type: 'done'; usage?: ChatMessage['usage'] }
  | { type: 'error'; message: string }

// ---------------------------------------------------------------------------
// Ledger (随手记账) — mirrors backend/app/workbench_ledger*.py response schemas
// ---------------------------------------------------------------------------

export type LedgerSource = 'quick' | 'ocr' | 'wechat_import' | 'alipay_import' | 'manual'
export type LedgerEntryType = 'expense' | 'income'

/** Sanitized, PII-stripped item produced by quick-parse / ocr-parse / import-bill preview. */
export interface LedgerDraftItem {
  occurred_date: string
  month: string
  entry_type?: LedgerEntryType
  amount: number
  category: string
  merchant: string
  payment_method: string
  note: string
  source: LedgerSource
  fingerprint: string
}

/** Request body item for POST /ledger/entries (LedgerEntryPayload). */
export interface LedgerEntryInput {
  occurred_date: string
  entry_type?: LedgerEntryType
  amount: number
  category: string
  merchant: string
  payment_method: string
  note: string
  source: LedgerSource
  fingerprint: string
}

/** PATCH /ledger/entries/{id} body (LedgerEntryPatchPayload); omitted fields stay unchanged. */
export interface LedgerEntryPatch {
  occurred_date?: string
  entry_type?: LedgerEntryType
  amount?: number
  category?: string
  merchant?: string
  payment_method?: string
  note?: string
}

export interface LedgerEntry extends LedgerEntryInput {
  id: string
  month: string
  entry_type: LedgerEntryType
  created_at: number
  updated_at: number
}

export interface LedgerSettings {
  monthly_budget: number
  strict_offline: boolean
}

export interface LedgerOverview {
  month: string
  available_months: string[]
  settings: LedgerSettings
  summary: {
    month_total: number
    month_income: number
    net_balance: number
    count: number
    expense_count: number
    income_count: number
    daily_avg: number
    budget: number
    budget_remaining: number
    budget_pct: number
    daily_allowance: number
  }
  categories: Array<{ name: string; total: number; count: number; pct: number }>
  income_categories: Array<{ name: string; total: number; count: number; pct: number }>
  hidden_leaks: Array<{ label: string; count: number; total: number; avg: number }>
  top_expenses: Array<{
    id: string
    amount: number
    category: string
    merchant: string
    occurred_date: string
  }>
  top_incomes?: Array<{
    id: string
    amount: number
    category: string
    merchant: string
    occurred_date: string
  }>
  entries: LedgerEntry[]
}

export interface LedgerCreateResult {
  ok: boolean
  inserted: LedgerEntry[]
  skipped: number
}

export interface LedgerOcrParseResponse {
  items: LedgerDraftItem[]
  raw_preview_sanitized: string
}

export interface LedgerBillSkipped {
  refund: number
  transfer: number
  income: number
  neutral: number
  invalid: number
}

interface LedgerBillImportStats {
  provider: string
  format: string
  count: number
  total: number
  expense_total?: number
  income_total?: number
  expense_count?: number
  income_count?: number
  skipped: LedgerBillSkipped
}

/** import-bill with dry_run=1: marks rows already stored so nothing is double-imported. */
export interface LedgerBillImportPreview extends LedgerBillImportStats {
  items: Array<LedgerDraftItem & { duplicate: boolean }>
  dry_run: true
  new_count: number
}

export interface LedgerBillImportResult extends LedgerBillImportStats {
  dry_run: false
  inserted: number
  skipped_duplicates: number
}

export interface CockpitPhase {
  name: string
  state: 'done' | 'active' | 'next'
}

export interface CockpitTask {
  id: string
  group: string
  title: string
  status: '待办' | '进行中' | '等待中' | '已完成'
  deadline: string
  deadline_nature: '已确认硬截止' | '个人计划' | '待确认'
  parked: boolean
  note: string
  completed_at: string
  completed_time: string
  created_at: number
  updated_at: number
}

export interface CockpitProject {
  id: string
  name: string
  domain: string
  status?: '推进中' | '持续领域' | '暂缓' | '已结项'
  north_star: string
  ddl: { label: string; date: string; days_left: number | null } | null
  next_node: { date: string; label: string }
  phases: CockpitPhase[]
  archived_wins: number
  snapshot: {
    facts: string[]
    blockers: string[]
    decisions: string[]
  }
  tasks: CockpitTask[]
  groups: Array<{ name: string; items: CockpitTask[] }>
  history: Array<{ date: string; text: string }>
  counts: {
    active: number
    doing: number
    waiting: number
    parked: number
    resolved_total: number
  }
  sort_order: number
  created_at: number
  updated_at: number
}

export interface CockpitTodayResolved {
  task_id: string
  project_id: string
  project_name: string
  title: string
  time: string
  updated_at: number
}

export interface CockpitState {
  today: string
  updated_at: number
  domains: string[]
  summary: {
    today_resolved_count: number
    active_projects_count: number
    archived_projects_count?: number
    active_todos_count: number
    nearest_ddl: {
      project_id: string
      project_name: string
      label: string
      date: string
      days_left: number
    } | null
  }
  today_resolved: CockpitTodayResolved[]
  projects: CockpitProject[]
}

/** FastAPI 422 emits `detail` as a list of {loc, msg, type}; turn it into a readable sentence. */
function formatErrorDetail(detail: unknown): string {
  if (Array.isArray(detail)) {
    const parts = detail
      .map((item) => {
        if (!item || typeof item !== 'object') return String(item)
        const err = item as { loc?: unknown; msg?: unknown }
        const path = Array.isArray(err.loc)
          ? err.loc
              .filter((seg) => seg !== 'body')
              .map((seg) => (typeof seg === 'number' ? `第 ${seg + 1} 条` : String(seg)))
              .join(' ')
          : ''
        const msg = typeof err.msg === 'string' ? err.msg : JSON.stringify(err)
        return path ? `${path}: ${msg}` : msg
      })
      .filter(Boolean)
    return parts.join('；')
  }
  if (detail !== null && typeof detail === 'object') return JSON.stringify(detail)
  return detail === undefined || detail === null ? '' : String(detail)
}

async function readErrorDetail(res: Response): Promise<string> {
  const fallback = `HTTP ${res.status}`
  try {
    const err = await res.json()
    return formatErrorDetail(err?.detail) || fallback
  } catch {
    return fallback
  }
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    credentials: 'same-origin',
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...(init?.headers || {}),
    },
  })
  if (!res.ok) throw new Error(await readErrorDetail(res))
  return res.json() as Promise<T>
}

const LEDGER_BASE = '/portal-api/workbench/ledger'

export const api = {
  getLoginHints: () => request<{ users: LoginHintUser[] }>('/portal-api/auth/users'),
  login: (name: string, password: string) =>
    request<{ user: UserProfile }>('/portal-api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ name, password }),
    }),
  register: (
    name: string,
    password: string,
    invite_code: string,
    email: string,
    email_code: string,
  ) =>
    request<{ user: UserProfile }>('/portal-api/auth/register', {
      method: 'POST',
      body: JSON.stringify({ name, password, invite_code, email, email_code }),
    }),
  sendEmailCode: (purpose: 'register' | 'change_email' | 'change_password', email = '') =>
    request<{
      ok: boolean
      email: string
      purpose: string
      cooldown_seconds: number
      expires_in_seconds: number
      dev_code?: string
    }>('/portal-api/auth/email-code/send', {
      method: 'POST',
      body: JSON.stringify({ purpose, email }),
    }),
  logout: () => request<{ ok: boolean }>('/portal-api/auth/logout', { method: 'POST' }),
  me: () =>
    request<{ user: UserProfile; agent_id: string; apps: PortalAppItem[] }>('/portal-api/auth/me'),
  updateProfile: (payload: {
    display_name?: string
    assistant_name?: string
    avatar_emoji?: string
  }) =>
    request<{ user: UserProfile }>('/portal-api/auth/profile', {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  changePassword: (
    payload:
      | { current_password: string; new_password: string }
      | { email_code: string; new_password: string },
  ) =>
    request<{ ok: boolean }>('/portal-api/auth/password', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateEmail: (email: string, email_code: string) =>
    request<{ ok: boolean; user: UserProfile }>('/portal-api/auth/email', {
      method: 'PATCH',
      body: JSON.stringify({ email, email_code }),
    }),
  uploadAvatar: (file: File, target: 'user' | 'assistant') => {
    const form = new FormData()
    form.append('file', file)
    return request<{ ok: boolean; url: string; user: UserProfile }>(
      `/portal-api/auth/avatar?target=${target}`,
      {
        method: 'POST',
        body: form,
      },
    )
  },
  resetAvatar: (target: 'user' | 'assistant') =>
    request<{ ok: boolean; user: UserProfile }>(`/portal-api/auth/avatar?target=${target}`, {
      method: 'DELETE',
    }),
  listSessions: () => request<{ sessions: ChatSession[] }>('/portal-api/sessions'),
  createSession: (title = '新对话', project_id?: string | null) =>
    request<{ session: ChatSession }>('/portal-api/sessions', {
      method: 'POST',
      body: JSON.stringify({ title, project_id: project_id || null }),
    }),
  renameSession: (id: string, title: string) =>
    request<{ ok: boolean; title: string }>(`/portal-api/sessions/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ title }),
    }),
  moveSessionToProject: (id: string, project_id: string | null) =>
    request<{ ok: boolean; title: string; project_id: string | null; session: ChatSession }>(
      `/portal-api/sessions/${id}`,
      {
        method: 'PATCH',
        body: JSON.stringify({ project_id }),
      },
    ),
  autoTitleSession: (id: string) =>
    request<{ ok: boolean; title: string }>(`/portal-api/sessions/${id}/auto-title`, {
      method: 'POST',
    }),
  compactSession: (id: string) =>
    request<CompactSessionResponse>(`/portal-api/sessions/${id}/compact`, {
      method: 'POST',
    }),
  deleteSession: (id: string) =>
    request<{ ok: boolean }>(`/portal-api/sessions/${id}`, { method: 'DELETE' }),
  getMessages: (id: string) =>
    request<{ messages: ChatMessage[]; active_run?: ActiveRunSnapshot | null }>(
      `/portal-api/sessions/${id}/messages`,
    ),
  stopSessionRun: (id: string) =>
    request<{ ok: boolean; stopped: boolean }>(`/portal-api/sessions/${id}/stop`, {
      method: 'POST',
    }),
  uploadImage: async (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<UploadedAttachment>('/portal-api/uploads', {
      method: 'POST',
      body: form,
    })
  },
  uploadVaultFile: async (
    file: File,
    opts?: { scope?: 'inbox' | 'artifacts' | 'archive'; dir?: string },
  ) => {
    const form = new FormData()
    form.append('file', file)
    const qs = new URLSearchParams()
    if (opts?.scope) qs.set('scope', opts.scope)
    if (opts?.dir) qs.set('dir', opts.dir)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request<UploadedAttachment>(`/portal-api/vault/upload${suffix}`, {
      method: 'POST',
      body: form,
    })
  },
  getVaultPage: (params: {
    tab?: 'all' | 'artifacts' | 'inbox'
    scope?: '' | 'inbox' | 'artifacts' | 'archive'
    dir?: string
    q?: string
    page?: number
    page_size?: number
  }) => {
    const qs = new URLSearchParams()
    if (params.tab) qs.set('tab', params.tab)
    if (params.scope) qs.set('scope', params.scope)
    if (params.dir) qs.set('dir', params.dir)
    if (params.q) qs.set('q', params.q)
    if (params.page) qs.set('page', String(params.page))
    if (params.page_size) qs.set('page_size', String(params.page_size))
    return request<VaultPageResponse>(`/portal-api/vault/page?${qs.toString()}`)
  },
  listVaultFiles: () => request<VaultFilesResponse>('/portal-api/vault/files'),
  browseVault: (scope: 'inbox' | 'artifacts' | 'archive', dir = '') =>
    request<VaultBrowseResponse>(
      `/portal-api/vault/browse?scope=${encodeURIComponent(scope)}&dir=${encodeURIComponent(dir)}`,
    ),
  searchVault: (q: string) =>
    request<{ files: VaultFileItem[]; folders: VaultFolderItem[] }>(
      `/portal-api/vault/search?q=${encodeURIComponent(q)}`,
    ),
  createVaultFolder: (scope: 'inbox' | 'artifacts' | 'archive', dir: string, name: string) =>
    request<{ ok: boolean; folder: { scope: string; path: string; name: string } }>(
      '/portal-api/vault/folders',
      {
        method: 'POST',
        body: JSON.stringify({ scope, dir, name }),
      },
    ),
  deleteVaultFolder: (scope: 'inbox' | 'artifacts' | 'archive', folderPath: string) =>
    request<{ ok: boolean }>(
      `/portal-api/vault/folders/${scope}/${folderPath
        .split('/')
        .map((seg) => encodeURIComponent(seg))
        .join('/')}`,
      { method: 'DELETE' },
    ),
  moveVaultFile: (payload: {
    from_scope: 'inbox' | 'artifacts' | 'archive'
    from_path: string
    to_scope: 'inbox' | 'artifacts' | 'archive'
    to_dir: string
    new_name?: string
  }) =>
    request<{ ok: boolean; file: { scope: string; path: string; name: string } }>(
      '/portal-api/vault/move',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      },
    ),
  deleteVaultFile: (scope: 'inbox' | 'artifacts' | 'archive', filePath: string) =>
    request<{ ok: boolean }>(
      `/portal-api/vault/files/${scope}/${filePath
        .split('/')
        .map((seg) => encodeURIComponent(seg))
        .join('/')}`,
      { method: 'DELETE' },
    ),
  listSkills: () => request<{ skills: SkillItem[]; tools?: ToolScriptItem[] }>('/portal-api/skills'),
  getSkill: (id: string) =>
    request<{ skill: SkillDetail }>(`/portal-api/skills/${encodeURIComponent(id)}`),
  saveSkill: (id: string, content: string) =>
    request<{ skill: SkillDetail }>(`/portal-api/skills/${encodeURIComponent(id)}`, {
      method: 'PUT',
      body: JSON.stringify({ content }),
    }),
  deleteSkill: (id: string) =>
    request<{ ok: boolean }>(`/portal-api/skills/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    }),
  listCronJobs: () =>
    request<{ scheduler: CronSchedulerStatus; jobs: CronJobItem[] }>('/portal-api/cron/jobs'),
  createCronJob: (payload: {
    name: string
    message: string
    schedule: CronSchedule
    description?: string
    enabled?: boolean
    delete_after_run?: boolean
    notify_mode?: CronNotifyMode
  }) =>
    request<{ ok: boolean; job: CronJobItem }>('/portal-api/cron/jobs', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateCronJob: (
    id: string,
    payload: {
      name?: string
      message?: string
      schedule?: CronSchedule
      description?: string
      enabled?: boolean
      delete_after_run?: boolean
      notify_mode?: CronNotifyMode
    },
  ) =>
    request<{ ok: boolean; job: CronJobItem }>(`/portal-api/cron/jobs/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  listNotifications: (limit = 12) =>
    request<{ notifications: PortalNotificationItem[] }>(
      `/portal-api/notifications?limit=${limit}`,
    ),
  dismissNotification: (id: string) =>
    request<{ ok: boolean; dismissed: boolean }>(
      `/portal-api/notifications/${encodeURIComponent(id)}/dismiss`,
      { method: 'POST' },
    ),
  dismissAllNotifications: () =>
    request<{ ok: boolean; count: number }>('/portal-api/notifications/dismiss-all', {
      method: 'POST',
    }),
  sendBannerNotification: (payload: {
    title: string
    body?: string
    level?: 'info' | 'success' | 'warning'
    action_route?: string
    action_label?: string
  }) =>
    request<{ ok: boolean; created: boolean; notification: PortalNotificationItem }>(
      '/portal-api/notify/banner',
      { method: 'POST', body: JSON.stringify(payload) },
    ),
  sendChatNotification: (payload: {
    title?: string
    content: string
    also_banner?: boolean
  }) =>
    request<{ ok: boolean; created: boolean; session_id: string; message: ChatMessage }>(
      '/portal-api/notify/chat',
      { method: 'POST', body: JSON.stringify(payload) },
    ),
  deleteCronJob: (id: string) =>
    request<{ ok: boolean }>(`/portal-api/cron/jobs/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    }),
  runCronJob: (id: string) =>
    request<{ ok: boolean; result?: unknown }>(
      `/portal-api/cron/jobs/${encodeURIComponent(id)}/run`,
      { method: 'POST' },
    ),
  getCronRuns: (id: string, limit = 20) =>
    request<{ runs: CronRunEntry[] }>(
      `/portal-api/cron/jobs/${encodeURIComponent(id)}/runs?limit=${limit}`,
    ),
  listReimbursements: () =>
    request<ReimbursementListResponse>('/portal-api/workbench/reimbursements'),
  createReimbursement: (payload: {
    spend_date: string
    title: string
    platform: string
    amount: number
    has_invoice: string
    has_order: string
    has_payment: string
    material_status: string
    claim_status: string
    note: string
    attachment_path?: string
  }) =>
    request<{ ok: boolean; item: ReimbursementItem }>('/portal-api/workbench/reimbursements', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateReimbursement: (
    rowIndex: number,
    payload: Partial<{
      expected_fingerprint: string
      spend_date: string
      title: string
      platform: string
      amount: number
      has_invoice: string
      has_order: string
      has_payment: string
      material_status: string
      claim_status: string
      note: string
      attachment_path: string
    }>,
  ) =>
    request<{ ok: boolean; item: ReimbursementItem }>(
      `/portal-api/workbench/reimbursements/${rowIndex}`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      },
    ),
  deleteReimbursement: (rowIndex: number, fingerprint?: string) =>
    request<{ ok: boolean }>(
      `/portal-api/workbench/reimbursements/${rowIndex}${
        fingerprint ? `?fp=${encodeURIComponent(fingerprint)}` : ''
      }`,
      { method: 'DELETE' },
    ),
  exportReimbursementsZip: async (rowIndices: number[]) => {
    const res = await fetch('/portal-api/workbench/reimbursements/export-zip', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ row_indices: rowIndices }),
    })
    if (!res.ok) throw new Error(`导出失败 (HTTP ${res.status})`)
    return res.blob()
  },
  getFocus: () => request<FocusState>('/portal-api/workbench/focus'),
  replaceFocus: (payload: { items: Array<Partial<FocusItem> & { title: string }>; external_links?: FocusExternalLink[] }) =>
    request<{ ok: boolean } & FocusState>('/portal-api/workbench/focus', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  addFocusItem: (payload: {
    title: string
    urgency?: FocusUrgency
    tag?: string
    tag_color?: FocusTagColor
    countdown?: string
    progress?: string
    source_url?: string
  }) =>
    request<{ ok: boolean; item: FocusItem; focus: FocusState }>('/portal-api/workbench/focus/items', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateFocusItem: (
    itemId: string,
    payload: Partial<{
      title: string
      urgency: FocusUrgency
      tag: string
      tag_color: FocusTagColor
      countdown: string
      progress: string
      source_url: string
      done: boolean
    }>,
  ) =>
    request<{ ok: boolean; item: FocusItem; focus: FocusState }>(
      `/portal-api/workbench/focus/items/${encodeURIComponent(itemId)}`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      },
    ),
  deleteFocusItem: (itemId: string) =>
    request<{ ok: boolean; focus: FocusState }>(
      `/portal-api/workbench/focus/items/${encodeURIComponent(itemId)}`,
      { method: 'DELETE' },
    ),
  clearDoneFocus: () =>
    request<{ ok: boolean; focus: FocusState }>('/portal-api/workbench/focus/clear-done', {
      method: 'POST',
    }),
  updateFocusLinks: (external_links: Array<{ id?: string; label: string; url: string }>) =>
    request<{ ok: boolean; focus: FocusState }>('/portal-api/workbench/focus/links', {
      method: 'PUT',
      body: JSON.stringify({ external_links }),
    }),
  extractFocusFromScreenshot: async (file: File) => {
    const form = new FormData()
    form.append('file', file)
    const res = await fetch('/portal-api/workbench/focus/ocr-extract', {
      method: 'POST',
      credentials: 'include',
      body: form,
    })
    if (!res.ok) throw new Error(await readErrorDetail(res))
    return res.json() as Promise<{
      ocr_text: string
      lines: string[]
      summary: string
      candidates: FocusOcrCandidate[]
    }>
  },
  confirmFocusOcr: (items: FocusOcrCandidate[], project_id: string | null = null) =>
    request<{
      ok: boolean
      added_count: number
      synced_cockpit_tasks: number
      focus: FocusState
    }>('/portal-api/workbench/focus/ocr-confirm', {
      method: 'POST',
      body: JSON.stringify({ items, project_id }),
    }),
  listWorkbenchModules: () =>
    request<WorkbenchModulesResponse>('/portal-api/workbench/modules'),
  saveWorkbenchModules: (items: Array<{ id: string; enabled?: boolean }>) =>
    request<WorkbenchModulesResponse>('/portal-api/workbench/modules', {
      method: 'PUT',
      body: JSON.stringify({ items }),
    }),
  getMicroApp: (appId: string) =>
    request<MicroAppDetailResponse>(`/portal-api/workbench/apps/${encodeURIComponent(appId)}`),
  getMicroAppData: (appId: string) =>
    request<{ data: Record<string, unknown> }>(
      `/portal-api/workbench/apps/${encodeURIComponent(appId)}/data`,
    ),
  saveMicroAppData: (appId: string, data: Record<string, unknown>) =>
    request<{ ok: boolean; data: Record<string, unknown> }>(
      `/portal-api/workbench/apps/${encodeURIComponent(appId)}/data`,
      {
        method: 'PUT',
        body: JSON.stringify({ data }),
      },
    ),
  getMicroAppHtml: (appId: string) =>
    request<MicroAppHtmlResponse>(
      `/portal-api/workbench/apps/${encodeURIComponent(appId)}/html`,
    ),
  invokeMicroAppCapability: (
    appId: string,
    action: string,
    params: Record<string, unknown> = {},
  ) =>
    request<{ ok: boolean; data: unknown }>(
      `/portal-api/workbench/apps/${encodeURIComponent(appId)}/capabilities/${encodeURIComponent(action)}`,
      {
        method: 'POST',
        body: JSON.stringify({ params }),
      },
    ),
  deleteMicroApp: (appId: string) =>
    request<{ ok: boolean }>(`/portal-api/workbench/apps/${encodeURIComponent(appId)}`, {
      method: 'DELETE',
    }),
  getPomodoro: () => request<PomodoroState>('/portal-api/workbench/pomodoro'),
  updatePomodoroSettings: (patch: Partial<PomodoroSettings>) =>
    request<{ ok: boolean; state: PomodoroState }>('/portal-api/workbench/pomodoro/settings', {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  recordPomodoroSession: (payload: {
    client_id?: string
    duration_minutes: number
    started_at?: number
    completed_at?: number
    tag?: string
    note?: string
  }) =>
    request<{ ok: boolean; duplicated: boolean; session: PomodoroSession; state: PomodoroState }>(
      '/portal-api/workbench/pomodoro/sessions',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      },
    ),
  deletePomodoroSession: (sessionId: string) =>
    request<{ ok: boolean; state: PomodoroState }>(
      `/portal-api/workbench/pomodoro/sessions/${encodeURIComponent(sessionId)}`,
      { method: 'DELETE' },
    ),
  logoutAll: () => request<{ ok: boolean }>('/portal-api/auth/logout-all', { method: 'POST' }),
  getLedger: (month?: string) =>
    request<LedgerOverview>(
      month ? `${LEDGER_BASE}?month=${encodeURIComponent(month)}` : LEDGER_BASE,
    ),
  createLedgerEntries: (items: LedgerEntryInput[]) =>
    request<LedgerCreateResult>(`${LEDGER_BASE}/entries`, {
      method: 'POST',
      body: JSON.stringify({ items }),
    }),
  updateLedgerEntry: (entryId: string, patch: LedgerEntryPatch) =>
    request<{ ok: boolean; item: LedgerEntry }>(
      `${LEDGER_BASE}/entries/${encodeURIComponent(entryId)}`,
      { method: 'PATCH', body: JSON.stringify(patch) },
    ),
  deleteLedgerEntry: (entryId: string) =>
    request<{ ok: boolean; id: string }>(
      `${LEDGER_BASE}/entries/${encodeURIComponent(entryId)}`,
      { method: 'DELETE' },
    ),
  updateLedgerSettings: (payload: { monthly_budget?: number; strict_offline?: boolean }) =>
    request<{ ok: boolean; settings: LedgerSettings }>(`${LEDGER_BASE}/settings`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  quickParseLedger: (text: string) =>
    request<{ items: LedgerDraftItem[] }>(`${LEDGER_BASE}/quick-parse`, {
      method: 'POST',
      body: JSON.stringify({ text }),
    }),
  ocrParseLedger: async (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<LedgerOcrParseResponse>(`${LEDGER_BASE}/ocr-parse`, {
      method: 'POST',
      body: form,
    })
  },
  importLedgerBill: async <D extends boolean>(
    file: File,
    dryRun: D,
  ): Promise<D extends true ? LedgerBillImportPreview : LedgerBillImportResult> => {
    const form = new FormData()
    form.append('file', file)
    return request(`${LEDGER_BASE}/import-bill${dryRun ? '?dry_run=1' : ''}`, {
      method: 'POST',
      body: form,
    })
  },
  exportLedgerCsv: async (month?: string) => {
    const res = await fetch(
      `${LEDGER_BASE}/export-csv${month ? `?month=${encodeURIComponent(month)}` : ''}`,
      { credentials: 'same-origin' },
    )
    if (!res.ok) throw new Error(await readErrorDetail(res))
    return res.blob()
  },
  wipeLedger: () =>
    request<{ ok: boolean; removed: number }>(`${LEDGER_BASE}/wipe`, {
      method: 'DELETE',
      body: JSON.stringify({ confirm: 'WIPE' }),
    }),
  getAnnualActivity: (year?: number) =>
    request<AnnualActivityResponse>(
      year ? `/portal-api/activity/year?year=${year}` : '/portal-api/activity/year',
    ),
  launchApp: (appId: string) =>
    request<{ url: string }>(`/portal-api/apps/${encodeURIComponent(appId)}/launch`),
  getPersona: () => request<PersonaData>('/portal-api/persona'),
  savePersona: (payload: {
    assistant_name: string
    assistant_emoji: string
    soul_md: string
    user_md: string
  }) =>
    request<{ user: UserProfile; soul_md: string; user_md: string }>('/portal-api/persona', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  getStatus: (refresh = false) =>
    request<CompanionStatus>(refresh ? '/portal-api/status?refresh=1' : '/portal-api/status'),
  listProjects: () => request<{ projects: ProjectItem[] }>('/portal-api/projects'),
  createProject: (payload: {
    name: string
    emoji: string
    summary: string
    brief_md?: string
  }) =>
    request<{ project: ProjectDetail }>('/portal-api/projects', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getProject: (id: string) => request<{ project: ProjectDetail }>(`/portal-api/projects/${id}`),
  updateProject: (
    id: string,
    payload: {
      name?: string
      emoji?: string
      summary?: string
      brief_md?: string
      memory_md?: string
    },
  ) =>
    request<{ project: ProjectDetail }>(`/portal-api/projects/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteProject: (id: string) =>
    request<{ ok: boolean }>(`/portal-api/projects/${id}`, { method: 'DELETE' }),
  distillProject: (id: string, session_id: string) =>
    request<{ ok: boolean; appended: string; memory_md: string }>(
      `/portal-api/projects/${id}/distill`,
      {
        method: 'POST',
        body: JSON.stringify({ session_id }),
      },
    ),

  // 时光简报 (Briefings)
  getBriefingsState: () => request<BriefingsState>('/portal-api/workbench/briefings/state'),

  // 项目驾驶舱 (Project Cockpit)
  getCockpitState: () => request<CockpitState>('/portal-api/workbench/cockpit/state'),
  getCockpitProject: (projectId: string) =>
    request<{ today: string; project: CockpitProject }>(
      `/portal-api/workbench/cockpit/projects/${encodeURIComponent(projectId)}`,
    ),
  updateBriefingsSettings: (patch: Partial<BriefingSettings>) =>
    request<{ ok: boolean; settings: BriefingSettings }>('/portal-api/workbench/briefings/settings', {
      method: 'PUT',
      body: JSON.stringify(patch),
    }),
  createBriefingStream: (payload: Omit<BriefingStream, 'cron_expr' | 'cron_job_id' | 'created_at' | 'updated_at'> & { cron_expr?: string }) =>
    request<{ ok: boolean; created: boolean; stream: BriefingStream; cron_synced: boolean; cron_warning?: string | null; state: BriefingsState }>(
      '/portal-api/workbench/briefings/streams',
      { method: 'POST', body: JSON.stringify(payload) },
    ),
  updateBriefingStream: (
    streamId: string,
    payload: Omit<BriefingStream, 'cron_expr' | 'cron_job_id' | 'created_at' | 'updated_at'> & { cron_expr?: string },
  ) =>
    request<{ ok: boolean; stream: BriefingStream; cron_synced: boolean; cron_warning?: string | null; state: BriefingsState }>(
      `/portal-api/workbench/briefings/streams/${encodeURIComponent(streamId)}`,
      { method: 'PUT', body: JSON.stringify(payload) },
    ),
  deleteBriefingStream: (streamId: string) =>
    request<{ ok: boolean; cron_removed: boolean; state: BriefingsState }>(
      `/portal-api/workbench/briefings/streams/${encodeURIComponent(streamId)}`,
      { method: 'DELETE' },
    ),
  generateBriefingNow: (streamId: string) =>
    request<{
      ok: boolean
      skipped?: boolean
      reason?: string
      issue?: BriefingIssueDetail
      delivery?: Record<string, unknown>
      sources_marked_seen?: number
    }>(`/portal-api/workbench/briefings/streams/${encodeURIComponent(streamId)}/generate`, {
      method: 'POST',
    }),
  listBriefingIssues: (params?: { stream_id?: string; cadence?: string; starred?: boolean; q?: string }) => {
    const qs = new URLSearchParams()
    if (params?.stream_id) qs.set('stream_id', params.stream_id)
    if (params?.cadence) qs.set('cadence', params.cadence)
    if (params?.starred) qs.set('starred', 'true')
    if (params?.q) qs.set('q', params.q)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request<{ issues: BriefingIssueMeta[] }>(`/portal-api/workbench/briefings/issues${suffix}`)
  },
  getBriefingIssue: (issueId: string) =>
    request<{ issue: BriefingIssueDetail }>(`/portal-api/workbench/briefings/issues/${encodeURIComponent(issueId)}`),
  patchBriefingIssue: (issueId: string, patch: { starred?: boolean }) =>
    request<{ ok: boolean; issue: BriefingIssueMeta }>(`/portal-api/workbench/briefings/issues/${encodeURIComponent(issueId)}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  deleteBriefingIssue: (issueId: string) =>
    request<{ ok: boolean }>(`/portal-api/workbench/briefings/issues/${encodeURIComponent(issueId)}`, {
      method: 'DELETE',
    }),

  // 底层信源采集与去重服务 (Source Fetcher Service)
  listSources: () => request<{ sources: SourceItem[] }>('/portal-api/sources'),
  upsertSource: (payload: SourceUpsertInput) =>
    request<{ source: SourceItem }>('/portal-api/sources', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  deleteSource: (sourceId: string) =>
    request<{ ok: boolean; deleted: string }>(`/portal-api/sources/${encodeURIComponent(sourceId)}`, {
      method: 'DELETE',
    }),
  testSourceDraft: (payload: {
    name?: string
    adapter: SourceAdapterType
    config: Record<string, unknown>
    limit?: number
  }) =>
    request<{ ok: boolean; count: number; items: NormalizedFeedItem[] }>('/portal-api/sources/test-draft', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  testSavedSource: (sourceId: string, limit = 3) =>
    request<{ ok: boolean; source_id: string; count: number; items: NormalizedFeedItem[] }>(
      `/portal-api/sources/${encodeURIComponent(sourceId)}/test?limit=${limit}`,
      { method: 'POST' },
    ),

  // Will-only admin beta application review
  listBetaApplications: (params?: { status?: string; q?: string }) => {
    const qs = new URLSearchParams()
    if (params?.status) qs.set('status', params.status)
    if (params?.q) qs.set('q', params.q)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request<BetaApplicationsListResponse>(`/portal-api/admin/beta-applications${suffix}`)
  },
  reviewBetaApplication: (
    appId: string,
    payload: { status?: 'pending' | 'approved' | 'rejected'; admin_note?: string },
  ) =>
    request<{ ok: boolean; email_queued?: boolean; item: BetaApplicationItem }>(
      `/portal-api/admin/beta-applications/${encodeURIComponent(appId)}`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      },
    ),
  resendBetaEmail: (appId: string, kind: 'apply' | 'approve') =>
    request<{ ok: boolean; detail: string; item: BetaApplicationItem }>(
      `/portal-api/admin/beta-applications/${encodeURIComponent(appId)}/resend-email`,
      {
        method: 'POST',
        body: JSON.stringify({ kind }),
      },
    ),
  sendTestBetaEmail: (to_email: string) =>
    request<{ ok: boolean; detail: string }>('/portal-api/admin/beta-mail/test', {
      method: 'POST',
      body: JSON.stringify({ to_email }),
    }),
  deleteBetaApplication: (appId: string) =>
    request<{ ok: boolean }>(`/portal-api/admin/beta-applications/${encodeURIComponent(appId)}`, {
      method: 'DELETE',
    }),

  // Will-only admin user management panel
  listAdminUsers: (params?: { status?: string; q?: string; sort?: string }) => {
    const qs = new URLSearchParams()
    if (params?.status) qs.set('status', params.status)
    if (params?.q) qs.set('q', params.q)
    if (params?.sort) qs.set('sort', params.sort)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request<AdminUsersListResponse>(`/portal-api/admin/users${suffix}`)
  },
  getAdminUserDetail: (userId: string) =>
    request<AdminUserDetailResponse>(`/portal-api/admin/users/${encodeURIComponent(userId)}`),
  updateAdminUser: (
    userId: string,
    payload: {
      status?: 'active' | 'disabled'
      disabled_reason?: string
      role?: 'user' | 'admin'
      daily_turns_limit?: number | null
      daily_tokens_limit?: number | null
      admin_note?: string
    },
  ) =>
    request<{ ok: boolean; user: AdminUserItem }>(
      `/portal-api/admin/users/${encodeURIComponent(userId)}`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      },
    ),
  forceLogoutAdminUser: (userId: string) =>
    request<{ ok: boolean }>(
      `/portal-api/admin/users/${encodeURIComponent(userId)}/force-logout`,
      { method: 'POST' },
    ),
  resetAdminUserPassword: (userId: string, new_password?: string) =>
    request<{ ok: boolean; temp_password: string }>(
      `/portal-api/admin/users/${encodeURIComponent(userId)}/reset-password`,
      {
        method: 'POST',
        body: JSON.stringify(new_password ? { new_password } : {}),
      },
    ),
  notifyAdminUser: (
    userId: string,
    payload: { title: string; body?: string; level?: 'info' | 'success' | 'warning' | 'error' },
  ) =>
    request<{ ok: boolean }>(
      `/portal-api/admin/users/${encodeURIComponent(userId)}/notify`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      },
    ),
  broadcastAdminNotice: (payload: {
    title: string
    body?: string
    level?: 'info' | 'success' | 'warning' | 'error'
    include_admins?: boolean
  }) =>
    request<{ ok: boolean; recipients_count: number }>('/portal-api/admin/users/broadcast', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  deleteAdminUser: (userId: string, confirm_name: string) =>
    request<{ ok: boolean }>(`/portal-api/admin/users/${encodeURIComponent(userId)}`, {
      method: 'DELETE',
      body: JSON.stringify({ confirm_name }),
    }),
}

export interface AdminUsersSummary {
  total_users: number
  admin_count: number
  active_count: number
  disabled_count: number
  new_7d_count: number
  dau: number
  wau: number
  today_turns: number
  today_tokens: number
  quota_warn_count: number
  global_turns_limit: number
  global_tokens_limit: number
}

export interface AdminUserItem {
  id: string
  display_name: string
  email: string
  avatar_emoji: string
  avatar_url: string
  assistant_name: string
  role: 'admin' | 'user'
  status: 'active' | 'disabled'
  disabled_reason: string
  admin_note: string
  daily_turns_limit: number | null
  daily_tokens_limit: number | null
  effective_turns_limit: number
  effective_tokens_limit: number
  created_at: number
  last_active_at: number
  today_turns: number
  today_tokens: number
  week_turns: number
  week_tokens: number
  sessions_count: number
  projects_count: number
  quota_state: 'ok' | 'warn' | 'exceeded' | 'unlimited'
  beta_affiliation: string
  beta_role_type: string
}

export interface AdminUsersListResponse {
  summary: AdminUsersSummary
  users: AdminUserItem[]
}

export interface AdminUserDailyPoint {
  date: string
  turns: number
  tokens: number
}

export interface AdminUserDetailResponse {
  user: AdminUserItem
  messages_count: number
  vault_files_count: number
  vault_bytes: number
  daily_series: AdminUserDailyPoint[]
}

export interface BetaSmtpStatus {
  configured: boolean
  host: string
  port: number
  from_email: string
  tls_mode: string
}

export interface BetaApplicationItem {
  id: string
  receipt_code: string
  name: string
  email: string
  affiliation: string
  role_type: string
  scenarios: string[]
  platform_pref: string
  note: string
  status: 'pending' | 'approved' | 'rejected'
  admin_note: string
  apply_email_status?: string
  approve_email_status?: string
  last_email_error?: string
  reviewed_by?: string | null
  reviewed_at?: number | null
  created_at: number
  updated_at: number
}

export interface BetaApplicationsListResponse {
  counts: { all: number; pending: number; approved: number; rejected: number }
  invite_code: string
  smtp?: BetaSmtpStatus
  items: BetaApplicationItem[]
}

export async function subscribePortalEvents(
  onEvent: (ev: PortalRealtimeEvent) => void,
  signal?: AbortSignal,
): Promise<number> {
  const res = await fetch('/portal-api/events', {
    method: 'GET',
    credentials: 'same-origin',
    headers: { Accept: 'text/event-stream' },
    signal,
  })
  if (!res.ok || !res.body) return res.status
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split('\n\n')
    buffer = parts.pop() || ''
    for (const block of parts) {
      for (const line of block.split('\n')) {
        if (!line.startsWith('data:')) continue
        const raw = line.slice(5).trim()
        if (!raw) continue
        try {
          onEvent(JSON.parse(raw) as PortalRealtimeEvent)
        } catch {
          // ignore malformed chunk
        }
      }
    }
  }
  return res.status
}

export async function attachSessionStream(
  sessionId: string,
  onEvent: (ev: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`/portal-api/sessions/${encodeURIComponent(sessionId)}/stream`, {
    method: 'GET',
    credentials: 'same-origin',
    signal,
  })
  if (!res.ok || !res.body) return
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split('\n\n')
    buffer = parts.pop() || ''
    for (const block of parts) {
      for (const line of block.split('\n')) {
        if (!line.startsWith('data:')) continue
        const raw = line.slice(5).trim()
        if (!raw) continue
        try {
          onEvent(JSON.parse(raw) as StreamEvent)
        } catch {
          // ignore
        }
      }
    }
  }
}

export async function streamChat(
  params: {
    session_id: string
    content: string
    images: string[]
    attachments?: string[]
    briefing_issue_id?: string
  },
  onEvent: (ev: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch('/portal-api/chat/stream', {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
    signal,
  })
  if (!res.ok || !res.body) {
    let detail = `HTTP ${res.status}`
    try {
      const err = await res.json()
      if (err?.detail) detail = String(err.detail)
    } catch {
      // ignore
    }
    throw new Error(detail)
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split('\n\n')
    buffer = parts.pop() || ''
    for (const block of parts) {
      const lines = block.split('\n')
      for (const line of lines) {
        if (!line.startsWith('data:')) continue
        const raw = line.slice(5).trim()
        if (!raw) continue
        try {
          onEvent(JSON.parse(raw) as StreamEvent)
        } catch {
          // ignore malformed chunk
        }
      }
    }
  }
}
