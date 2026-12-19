import { describe, expect, it } from 'vitest'

import { readEventData } from './research'

function message(data: string): MessageEvent<string> {
  return { data } as MessageEvent<string>
}

describe('readEventData', () => {
  it('parses a JSON payload', () => {
    expect(readEventData(message('{"code":"gateway_auth"}'))).toEqual({ code: 'gateway_auth' })
  })

  it('returns null for missing or invalid JSON instead of throwing', () => {
    expect(readEventData(message(''))).toBeNull()
    expect(readEventData(message('{'))).toBeNull()
    expect(readEventData({} as Event)).toBeNull()
  })
})
