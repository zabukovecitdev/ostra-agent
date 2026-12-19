import { de } from './de'
import { en } from './en'
import { es } from './es'
import { sl } from './sl'
import type { Messages } from './types'

/**
 * The languages the page speaks. To add one, copy `en.ts`, translate the
 * texts and add it here. English is the fallback.
 */
export const catalogs = { en, es, de, sl } as const

export type Locale = keyof typeof catalogs

const locales = new Set<string>(Object.keys(catalogs))

/** True when `value` is one of the languages in `catalogs`. */
export function isLocale(value: string): value is Locale {
  return locales.has(value)
}

/** The language subtag of a BCP 47 tag, so `de-AT` and `de_AT` both become `de`. */
export function baseLanguage(tag: string): string {
  return tag.trim().toLowerCase().replaceAll('_', '-').split('-')[0] ?? ''
}

function browserLanguages(
  preferred: readonly string[] | undefined = typeof navigator === 'undefined' ? [] : navigator.languages,
  fallback: string | undefined = typeof navigator === 'undefined' ? undefined : navigator.language,
): readonly string[] {
  if (preferred && preferred.length) return preferred
  return fallback ? [fallback] : []
}

/**
 * Picks the language: `?lang=sl` in the address wins, then the browser's
 * preferred languages in order, then English. An unknown `?lang=` falls back
 * to English instead of the browser, because the address asked for a language
 * by hand.
 */
export function pickLocale(
  query = typeof window === 'undefined' ? '' : window.location.search,
  preferred: readonly string[] = browserLanguages(),
): Locale {
  const requested = new URLSearchParams(query.startsWith('?') || query === '' ? query : `?${query}`).get('lang')
  if (requested !== null && requested.trim() !== '') {
    const base = baseLanguage(requested)
    return isLocale(base) ? base : 'en'
  }
  for (const tag of preferred) {
    const base = baseLanguage(tag)
    if (isLocale(base)) return base
  }
  return 'en'
}

/** The texts for a locale, always a real catalog. */
export function messagesFor(locale: string): Messages {
  return isLocale(locale) ? catalogs[locale] : catalogs.en
}
