import { de } from './de'
import { en } from './en'
import { es } from './es'
import { sl } from './sl'
import { errorCodes, type ErrorCode, type Messages } from './types'

export type { ErrorCode, Messages, ResourceKind } from './types'

/**
 * The languages the page speaks. To add one, copy `en.ts`, translate the
 * texts and add it here. The first one is the fallback.
 */
const catalogs: Record<string, Messages> = { en, es, de, sl }

/**
 * Picks the language: `?lang=sl` in the address wins, then the browser's
 * preferred languages in order, then English.
 */
export function pickLocale(
  query = window.location.search,
  preferred: readonly string[] = navigator.languages,
): string {
  const wanted = [new URLSearchParams(query).get('lang') ?? '', ...preferred]
  for (const tag of wanted) {
    const base = tag.toLowerCase().split('-')[0]
    if (base in catalogs) return base
  }
  return 'en'
}

export const locale = pickLocale()

/** The texts in the chosen language. */
export const t: Messages = catalogs[locale]

/** Turns any code, including one this page does not know yet, into a known one. */
export function toErrorCode(code: unknown): ErrorCode {
  return errorCodes.includes(code as ErrorCode) ? (code as ErrorCode) : 'error'
}
