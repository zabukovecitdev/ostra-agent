import { plural, type Messages } from './types'

export const sl: Messages = {
  pageTitle: 'Raziskovanje',
  pageDescription: 'Poišči najboljše članke in dokumentacijo za učenje katere koli teme.',
  brandName: 'Ostra',
  languageLabel: 'Jezik',
  languageNames: { en: 'EN', sl: 'SL', de: 'DE', es: 'ES' },
  topicLabel: 'Tema',
  placeholder: 'Kaj se želiš naučiti?',
  search: 'Išči',
  searching: 'Iščem…',
  intro: 'Vpiši katero koli temo in agent bo na spletu poiskal najboljše članke in dokumentacijo za učenje.',
  logToggle: (n) => `Dnevnik · ${n}`,
  showLog: 'Prikaži dnevnik',
  hideLog: 'Skrij dnevnik',
  statusBarLabel: 'Stanje iskanja',
  runSummary: (steps, sources) =>
    plural('sl', steps, {
      one: '{n} korak iskanja',
      two: '{n} koraka iskanja',
      few: '{n} koraki iskanja',
      other: '{n} korakov iskanja',
    }) +
    (sources > 0
      ? ` · ${plural('sl', sources, {
          one: '{n} vir',
          two: '{n} vira',
          few: '{n} viri',
          other: '{n} virov',
        })}`
      : ''),
  runFailed: 'Iskanje ni uspelo',
  stages: {
    exploring: 'Iščem sorodne teme',
    planning: 'Načrtujem iskanja',
    searching: 'Iščem po spletu',
    searchingProgress: (done, total) => `Iščem po spletu · ${done} od ${total}`,
    ranking: 'Izbiram najboljše povezave',
    reading: 'Berem najboljše strani',
    readingProgress: (done, total) => `Berem najboljše strani · ${done} od ${total}`,
    writing: 'Pišem odgovor',
  },
  steps: {
    relatedTopics: (n) =>
      plural('sl', n, {
        one: 'Najdena {n} sorodna tema',
        two: 'Najdeni {n} sorodni temi',
        few: 'Najdene {n} sorodne teme',
        other: 'Najdenih {n} sorodnih tem',
      }),
    plannedSearches: (n) =>
      plural('sl', n, {
        one: 'Načrtovano {n} iskanje',
        two: 'Načrtovani {n} iskanji',
        few: 'Načrtovana {n} iskanja',
        other: 'Načrtovanih {n} iskanj',
      }),
    searched: (query) => `Poiskano „${query}“`,
    results: (n) => plural('sl', n, { one: '{n} zadetek', two: '{n} zadetka', few: '{n} zadetki', other: '{n} zadetkov' }),
    pickedLinks: (n) =>
      plural('sl', n, {
        one: 'Izbrana najboljša povezava',
        two: 'Izbrani najboljši {n} povezavi',
        few: 'Izbrane najboljše {n} povezave',
        other: 'Izbranih najboljših {n} povezav',
      }),
    readPage: (host) => `Prebrano ${host}`,
    readOk: 'ok',
    readFailed: 'ni uspelo',
  },
  relatedTopicsLabel: 'Sorodne teme',
  nextTopicsLabel: 'Naslednje teme',
  sourcesLabel: 'Viri',
  sourcesHeading: (n) => `Viri · ${n}`,
  showAllSources: (n) =>
    plural('sl', n, {
      one: 'Prikaži {n} vir',
      // Dual also covers 102, 202, … so include {n} without "oba" (which already means "both").
      two: 'Prikaži {n} vira',
      few: 'Prikaži vse {n} vire',
      other: 'Prikaži vseh {n} virov',
    }),
  showFewerSources: 'Prikaži manj virov',
  sourcesPanelLabel: 'Viri',
  closeSources: 'Zapri vire',
  fetchStatus: {
    reading: 'Berem',
    read: 'Prebrano',
    failed: 'Ni uspelo',
    skipped_video: 'Video',
    not_fetched: 'Ni pridobljeno',
  },
  backToGuide: 'Nazaj na vodič',
  backToSummary: 'Nazaj na povzetek',
  copyMarkdown: 'Kopiraj',
  copied: 'Kopirano',
  openOriginal: 'Odpri izvirnik',
  sourceFailedTitle: 'Te strani ni bilo mogoče prebrati',
  sourceFailedFallback: 'Pridobivanje je spodletelo brez podrobne napake.',
  sourceSkippedVideo: 'Video povezav ne pretvorimo v Markdown. Odpri izvirnik.',
  sourceNotFetched: 'Ta povezava je bila izbrana, a v tem zagonu ni bila prebrana. Odpri izvirnik.',
  sourceEmptyMarkdown: 'Stran je bila prebrana, a nima Markdown vsebine.',
  sourceReading: 'Berem to stran…',
  tryThisLabel: 'Poskusi to',
  completedSteps: (n) =>
    plural('sl', n, {
      one: '{n} korak iskanja',
      two: '{n} koraka iskanja',
      few: '{n} koraki iskanja',
      other: '{n} korakov iskanja',
    }),
  expandSteps: 'Prikaži korake iskanja',
  collapseSteps: 'Skrij korake iskanja',
  oneStep: 'En korak',
  allSteps: 'Vsi koraki',
  guideViewLabel: 'Pogled vodiča',
  stepOf: (current, total) => `Korak ${current} od ${total}`,
  stepsCount: (n) =>
    plural('sl', n, {
      one: '{n} korak',
      two: '{n} koraka',
      few: '{n} koraki',
      other: '{n} korakov',
    }),
  previousStep: '← Prejšnji',
  nextStep: 'Naslednji →',
  goToStep: (n) => `Pojdi na korak ${n}`,
  citationLabel: (n) => `Pojdi na vir ${n}`,
  searchTopic: (topic) => `Išči „${topic}“`,
  kinds: {
    documentation: 'Dokumentacija',
    tutorial: 'Vodič',
    article: 'Članek',
    course: 'Tečaj',
    video: 'Video',
    reference: 'Referenca',
    other: 'Drugo',
  },
  somethingWentWrong: 'Prišlo je do napake.',
  closeToast: 'Zapri',
  notificationsLabel: 'Obvestila',
  opensInNewTab: 'Odpre se v novem zavihku',
  threads: {
    label: 'Niti',
    show: 'Prikaži niti',
    new: 'Nova nit',
    empty: 'Ni še nobene niti.',
    searches: 'Iskanja v tej niti',
    deleteThread: (title) => `Izbriši nit »${title}«`,
    confirmDelete: 'Izbrišem to nit?',
    deleteNote: 'Nit z vsemi iskanji izgine s seznama.',
    cancel: 'Prekliči',
    delete: 'Izbriši',
    deleteFailed: 'Niti ni bilo mogoče izbrisati',
  },
  errors: {
    gateway_auth: {
      title: 'AI prehod je zavrnil API ključ',
      description: 'Preveri GATEWAY_API_KEY v .env in znova zaženi API.',
    },
    gateway_model: {
      title: 'AI prehod ne pozna tega modela',
      description: 'Preveri GATEWAY_MODEL in GATEWAY_BASE_URL v .env.',
    },
    gateway_unreachable: {
      title: 'AI prehod ni dosegljiv',
      description: 'Preveri GATEWAY_BASE_URL v .env in ali prehod teče.',
    },
    gateway_paused: {
      title: 'AI prehod se ne odziva',
      description: 'Večkrat zapored ni uspel. Poskusi znova čez nekaj sekund.',
    },
    langfuse_auth: {
      title: 'Langfuse je zavrnil API ključa',
      description: 'Preveri LANGFUSE_PUBLIC_KEY in LANGFUSE_SECRET_KEY v .env in znova zaženi API.',
    },
    langfuse_unreachable: {
      title: 'Langfuse ni dosegljiv',
      description: 'Preveri LANGFUSE_BASE_URL v .env in ali Langfuse teče.',
    },
    langfuse_prompt_missing: {
      title: 'V Langfuse manjka poziv',
      description: 'Zaženi scripts/upload_prompts.py, da doda pozive z oznako production.',
    },
    langfuse_error: {
      title: 'Langfuse ni poslal poziva',
      description: 'Preveri LANGFUSE_BASE_URL v .env. Podrobnosti so v dnevniku API-ja.',
    },
    thread_not_found: {
      title: 'Ta nit ne obstaja več',
      description: 'Bila je izbrisana. Začni novo nit.',
    },
    internal: {
      title: 'Raziskovalna storitev je naletela na nepričakovano napako',
      description: 'Podrobnosti so v dnevniku API-ja.',
    },
    service_unreachable: {
      title: 'Raziskovalna storitev ni dosegljiva',
      description: 'Preveri, ali API teče. Če se ob zagonu ustavi, njegov dnevnik pove, katere nastavitve v .env popraviti.',
    },
    no_result: {
      title: 'Iskanje ni našlo nobene povezave',
      description: 'Poskusi z drugo ali širšo temo.',
    },
    error: {
      title: 'Iskanje se je ustavilo',
      description: 'Podrobnosti so v dnevniku API-ja.',
    },
  },
}
