import { plural, type Messages } from './types'

export const sl: Messages = {
  pageTitle: 'Raziskovanje',
  pageDescription: 'Poišči najboljše članke in dokumentacijo za učenje katere koli teme.',
  topicLabel: 'Tema',
  placeholder: 'Kaj se želiš naučiti?',
  search: 'Išči',
  searching: 'Iščem…',
  intro: 'Vpiši katero koli temo in agent bo na spletu poiskal najboljše članke in dokumentacijo za učenje.',
  stages: {
    exploring: 'Iščem sorodne teme',
    planning: 'Načrtujem iskanja',
    searching: 'Iščem po spletu',
    searchingProgress: (done, total) => `Iščem po spletu · ${done} od ${total}`,
    ranking: 'Izbiram najboljše povezave',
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
  },
  relatedTopicsLabel: 'Sorodne teme',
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
