import { describe, expect, it } from 'vitest'

import health from '../../public/health.json'

describe('health', () => {
  it('serves a static health file for smoke checks and uptime monitors', () => {
    expect(health.status).toBe('ok')
  })
})
