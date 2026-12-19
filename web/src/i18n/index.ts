import { messagesFor, pickLocale } from './locale'

export type { ErrorCode, Messages, ResourceKind } from './types'
export { errorCodes, kindLabel, plural, toErrorCode } from './types'
export { catalogs, isLocale, pickLocale, type Locale } from './locale'

export const locale = pickLocale()

/** The texts in the chosen language. */
export const t = messagesFor(locale)
