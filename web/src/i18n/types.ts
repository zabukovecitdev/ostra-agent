/**
 * The error codes the page can show. Most come from the API's `error` event
 * (see `errors.py` and the README). `service_unreachable` and `no_result` are
 * found by the page itself. `error` is the fallback for a code it does not know.
 */
export const errorCodes = [
  'gateway_auth',
  'gateway_model',
  'gateway_unreachable',
  'gateway_paused',
  'langfuse_auth',
  'langfuse_unreachable',
  'langfuse_prompt_missing',
  'langfuse_error',
  'thread_not_found',
  'internal',
  'service_unreachable',
  'no_result',
  'error',
] as const

export type ErrorCode = (typeof errorCodes)[number]

/** The kinds of link the agent returns, as `ResourceKind` in `models.py` lists them. */
export type ResourceKind = 'documentation' | 'tutorial' | 'article' | 'course' | 'video' | 'reference' | 'other'

/**
 * Every text a language file must have. TypeScript fails the build when one is missing.
 * Texts with a number are functions, so each language can use its own plural forms.
 */
export type Messages = {
  pageTitle: string
  pageDescription: string
  /** Product name shown in the top header, e.g. "Ostra". */
  brandName: string
  /** Accessible name for the language switcher. */
  languageLabel: string
  /** Short names for each UI language in the switcher. */
  languageNames: { en: string; sl: string; de: string; es: string }
  topicLabel: string
  placeholder: string
  search: string
  searching: string
  intro: string
  /** Status-bar toggle while a run is open: "Log · N". */
  logToggle: (n: number) => string
  /** Finished status-bar button to open the research log. */
  showLog: string
  /** Finished status-bar button to hide the research log. */
  hideLog: string
  /** Accessible name for the pinned status / log bar. */
  statusBarLabel: string
  /** Concise finished-run summary in the status bar. */
  runSummary: (steps: number, sources: number) => string
  /** Short status-bar label when a run ends in error. */
  runFailed: string
  stages: {
    exploring: string
    planning: string
    searching: string
    searchingProgress: (done: number, total: number) => string
    ranking: string
    reading: string
    readingProgress: (done: number, total: number) => string
    writing: string
  }
  steps: {
    relatedTopics: (n: number) => string
    plannedSearches: (n: number) => string
    searched: (query: string) => string
    results: (n: number) => string
    pickedLinks: (n: number) => string
    readPage: (host: string) => string
    readOk: string
    readFailed: string
  }
  relatedTopicsLabel: string
  nextTopicsLabel: string
  sourcesLabel: string
  /** Section heading with the source count, e.g. "Sources · 10". */
  sourcesHeading: (n: number) => string
  /** Expand the compact source list past the first few rows. */
  showAllSources: (n: number) => string
  /** Collapse the source list back to the first few rows. */
  showFewerSources: string
  /** Accessible name for the sources sidebar / drawer. */
  sourcesPanelLabel: string
  /** Close control for the narrow-screen sources drawer. */
  closeSources: string
  /** Per-source fetch status pills in the sources sidebar. */
  fetchStatus: {
    reading: string
    read: string
    failed: string
    skipped_video: string
    not_fetched: string
  }
  /** Center-pane control to leave the source viewer and return to the guide. */
  backToGuide: string
  /** Center-pane control to leave the source viewer and return to the summary. */
  backToSummary: string
  /** Copy crawled Markdown to the clipboard. */
  copyMarkdown: string
  /** Brief confirmation after a successful copy. */
  copied: string
  /** Open the original source URL. */
  openOriginal: string
  sourceFailedTitle: string
  sourceFailedFallback: string
  sourceSkippedVideo: string
  sourceNotFetched: string
  /** Read succeeded but crawled Markdown was empty / whitespace-only. */
  sourceEmptyMarkdown: string
  sourceReading: string
  tryThisLabel: string
  /** Compact line after a run finishes: how many progress steps are hidden. */
  completedSteps: (n: number) => string
  /** Screen-reader / button hint when the finished log is collapsed. */
  expandSteps: string
  /** Screen-reader / button hint when the finished log is expanded. */
  collapseSteps: string
  /** Segmented control: show one guide step at a time. */
  oneStep: string
  /** Segmented control: show every guide step stacked. */
  allSteps: string
  /** Accessible name for the one-step / all-steps control group. */
  guideViewLabel: string
  /** One-step progress, e.g. "Step 2 of 6". */
  stepOf: (current: number, total: number) => string
  /** All-steps count, e.g. "6 steps". */
  stepsCount: (n: number) => string
  previousStep: string
  nextStep: string
  /** Accessible name for a step-dot control. */
  goToStep: (n: number) => string
  citationLabel: (n: number) => string
  searchTopic: (topic: string) => string
  kinds: Record<ResourceKind, string>
  somethingWentWrong: string
  closeToast: string
  notificationsLabel: string
  opensInNewTab: string
  threads: {
    label: string
    /** Button that opens the list on a narrow screen. */
    show: string
    new: string
    empty: string
    /** Accessible name for the searches of the open thread. */
    searches: string
    deleteThread: (title: string) => string
    confirmDelete: string
    deleteNote: string
    cancel: string
    delete: string
    deleteFailed: string
  }
  errors: Record<ErrorCode, { title: string; description: string }>
}

/** Turns any code, including one this page does not know yet, into a known one. */
export function toErrorCode(code: unknown): ErrorCode {
  return errorCodes.includes(code as ErrorCode) ? (code as ErrorCode) : 'error'
}

/** The translated name of a link kind. Unknown kinds use the "other" label. */
export function kindLabel(kinds: Record<ResourceKind, string>, kind: string): string {
  return Object.hasOwn(kinds, kind) ? kinds[kind as ResourceKind] : kinds.other
}

/** The plural forms of one text. `{n}` is replaced by the number. `other` is required. */
export type PluralForms = Partial<Record<Intl.LDMLPluralRule, string>> & { other: string }

/**
 * Picks the right plural form for a number in a language. English has `one` and `other`,
 * Slovenian also has `two` and `few`. `Intl.PluralRules` knows the rules of every language.
 */
export function plural(locale: string, n: number, forms: PluralForms): string {
  const rule = new Intl.PluralRules(locale).select(n)
  return (forms[rule] ?? forms.other).replace('{n}', String(n))
}
