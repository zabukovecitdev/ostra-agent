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
  'internal',
  'service_unreachable',
  'no_result',
  'error',
] as const

export type ErrorCode = (typeof errorCodes)[number]

/** Every text a language file must have. TypeScript fails the build when one is missing. */
export type Messages = {
  somethingWentWrong: string
  closeToast: string
  errors: Record<ErrorCode, { title: string; description: string }>
}
