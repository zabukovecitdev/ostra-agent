import type { Messages } from './types'

export const sl: Messages = {
  somethingWentWrong: 'Prišlo je do napake.',
  closeToast: 'Zapri',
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
