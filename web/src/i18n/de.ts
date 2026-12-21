import { plural, type Messages } from './types'

export const de: Messages = {
  pageTitle: 'Recherche',
  pageDescription: 'Finde die besten Artikel und Dokumentationen, um jedes Thema zu lernen.',
  brandName: 'Ostra',
  languageLabel: 'Sprache',
  languageNames: { en: 'EN', sl: 'SL', de: 'DE', es: 'ES' },
  topicLabel: 'Thema',
  placeholder: 'Was möchtest du lernen?',
  search: 'Suchen',
  searching: 'Suche läuft…',
  intro: 'Gib ein beliebiges Thema ein, und der Agent sucht im Web die besten Artikel und Dokumentationen, um es zu lernen.',
  logToggle: (n) => `Protokoll · ${n}`,
  showLog: 'Protokoll anzeigen',
  hideLog: 'Protokoll ausblenden',
  statusBarLabel: 'Recherchestatus',
  runSummary: (steps, sources) =>
    plural('de', steps, {
      one: '{n} Rechercheschritt',
      other: '{n} Rechercheschritte',
    }) +
    (sources > 0
      ? ` · ${plural('de', sources, { one: '{n} Quelle', other: '{n} Quellen' })}`
      : ''),
  runFailed: 'Recherche fehlgeschlagen',
  stages: {
    exploring: 'Suche verwandte Themen',
    planning: 'Plane Suchanfragen',
    searching: 'Durchsuche das Web',
    searchingProgress: (done, total) => `Durchsuche das Web · ${done} von ${total}`,
    ranking: 'Wähle die besten Links aus',
    reading: 'Lese die besten Seiten',
    readingProgress: (done, total) => `Lese die besten Seiten · ${done} von ${total}`,
    writing: 'Schreibe die Antwort',
  },
  steps: {
    relatedTopics: (n) => plural('de', n, { one: '{n} verwandtes Thema gefunden', other: '{n} verwandte Themen gefunden' }),
    plannedSearches: (n) => plural('de', n, { one: '{n} Suche geplant', other: '{n} Suchen geplant' }),
    searched: (query) => `Gesucht: „${query}“`,
    results: (n) => plural('de', n, { other: '{n} Treffer' }),
    pickedLinks: (n) => plural('de', n, { one: 'Den besten Link ausgewählt', other: 'Die besten {n} Links ausgewählt' }),
    readPage: (host) => `Gelesen: ${host}`,
    readOk: 'ok',
    readFailed: 'fehlgeschlagen',
  },
  relatedTopicsLabel: 'Verwandte Themen',
  nextTopicsLabel: 'Nächste Themen',
  sourcesLabel: 'Quellen',
  sourcesHeading: (n) => `Quellen · ${n}`,
  showAllSources: (n) =>
    plural('de', n, { one: 'Alle {n} Quelle anzeigen', other: 'Alle {n} Quellen anzeigen' }),
  showFewerSources: 'Weniger Quellen anzeigen',
  sourcesPanelLabel: 'Quellen',
  closeSources: 'Quellen schließen',
  fetchStatus: {
    reading: 'Wird gelesen',
    read: 'Gelesen',
    failed: 'Fehlgeschlagen',
    skipped_video: 'Video',
    not_fetched: 'Nicht abgerufen',
  },
  tryThisLabel: 'Probiere das',
  completedSteps: (n) =>
    plural('de', n, { one: '{n} Rechercheschritt', other: '{n} Rechercheschritte' }),
  expandSteps: 'Rechercheschritte anzeigen',
  collapseSteps: 'Rechercheschritte ausblenden',
  oneStep: 'Ein Schritt',
  allSteps: 'Alle Schritte',
  guideViewLabel: 'Ansicht der Anleitung',
  stepOf: (current, total) => `Schritt ${current} von ${total}`,
  stepsCount: (n) => plural('de', n, { one: '{n} Schritt', other: '{n} Schritte' }),
  previousStep: '← Zurück',
  nextStep: 'Weiter →',
  goToStep: (n) => `Zu Schritt ${n}`,
  citationLabel: (n) => `Zur Quelle ${n}`,
  searchTopic: (topic) => `„${topic}“ suchen`,
  kinds: {
    documentation: 'Dokumentation',
    tutorial: 'Tutorial',
    article: 'Artikel',
    course: 'Kurs',
    video: 'Video',
    reference: 'Referenz',
    other: 'Sonstiges',
  },
  somethingWentWrong: 'Etwas ist schiefgelaufen.',
  closeToast: 'Schließen',
  notificationsLabel: 'Benachrichtigungen',
  opensInNewTab: 'Öffnet in einem neuen Tab',
  errors: {
    gateway_auth: {
      title: 'Das KI-Gateway hat den API-Schlüssel abgelehnt',
      description: 'Prüfe GATEWAY_API_KEY in .env und starte die API neu.',
    },
    gateway_model: {
      title: 'Das KI-Gateway kennt dieses Modell nicht',
      description: 'Prüfe GATEWAY_MODEL und GATEWAY_BASE_URL in .env.',
    },
    gateway_unreachable: {
      title: 'Das KI-Gateway ist nicht erreichbar',
      description: 'Prüfe GATEWAY_BASE_URL in .env und ob das Gateway läuft.',
    },
    gateway_paused: {
      title: 'Das KI-Gateway antwortet nicht',
      description: 'Es ist mehrmals hintereinander fehlgeschlagen. Versuche es in ein paar Sekunden erneut.',
    },
    langfuse_auth: {
      title: 'Langfuse hat die API-Schlüssel abgelehnt',
      description: 'Prüfe LANGFUSE_PUBLIC_KEY und LANGFUSE_SECRET_KEY in .env und starte die API neu.',
    },
    langfuse_unreachable: {
      title: 'Langfuse ist nicht erreichbar',
      description: 'Prüfe LANGFUSE_BASE_URL in .env und ob Langfuse läuft.',
    },
    langfuse_prompt_missing: {
      title: 'In Langfuse fehlt ein Prompt',
      description: 'Führe scripts/upload_prompts.py aus, um die Prompts mit dem Label production anzulegen.',
    },
    langfuse_error: {
      title: 'Langfuse konnte keinen Prompt senden',
      description: 'Prüfe LANGFUSE_BASE_URL in .env. Details stehen im Log der API.',
    },
    internal: {
      title: 'Im Recherchedienst ist ein unerwarteter Fehler aufgetreten',
      description: 'Details stehen im Log der API.',
    },
    service_unreachable: {
      title: 'Der Recherchedienst ist nicht erreichbar',
      description: 'Prüfe, ob die API läuft. Wenn sie beim Start abbricht, nennt ihr Log die Einstellungen, die in .env zu korrigieren sind.',
    },
    no_result: {
      title: 'Die Suche hat keine Links gefunden',
      description: 'Versuche ein anderes oder breiteres Thema.',
    },
    error: {
      title: 'Die Suche wurde abgebrochen',
      description: 'Details stehen im Log der API.',
    },
  },
}
