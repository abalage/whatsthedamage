/**
 * Unit tests for UTC month-key derivation in dateUtils
 * @module test/dateUtils
 */

const originalTz = process.env.TZ
process.env.TZ = 'America/New_York'

import { describe, it, expect, beforeAll, afterAll } from 'vitest'
import { getMonthKey } from '../src/js/dateUtils'

describe('getMonthKey UTC derivation', () => {
  beforeAll(() => {
    // Guard: these regression cases only bite when the runner is west of
    // UTC. Fail loudly if the TZ pin did not take effect (EST = UTC-5).
    expect(new Date('2026-03-01T00:00:00Z').getTimezoneOffset()).toBe(300)
  })

  afterAll(() => {
    // Restore the worker's timezone so test files scheduled after this one
    // in the same Vitest worker are not affected.
    process.env.TZ = originalTz
  })

  it('derives the month key from the UTC date of a date-only ISO string', () => {
    // UTC midnight of 2026-03-01 is 2026-02-28 19:00 in America/New_York
    expect(getMonthKey('2026-03-01')).toBe('2026-03')
  })

  it('does not shift into the previous year for January dates', () => {
    // UTC midnight of 2026-01-01 is 2025-12-31 19:00 in America/New_York
    expect(getMonthKey('2026-01-01')).toBe('2026-01')
  })

  it('derives the month key from UTC components of a Date object', () => {
    // 2026-11-30T23:30:00Z
    expect(getMonthKey(new Date('2026-11-30T23:30:00Z'))).toBe('2026-11')
  })

  it('derives the month key from the UTC instant of offset-bearing ISO strings', () => {
    // 2026-03-01T00:30:00+05:00 is 2026-02-28T19:30:00Z
    expect(getMonthKey('2026-03-01T00:30:00+05:00')).toBe('2026-02')
  })

  it('returns unknown for null input', () => {
    expect(getMonthKey(null)).toBe('unknown')
  })

  it('returns unknown for an unparseable string', () => {
    expect(getMonthKey('not-a-date')).toBe('unknown')
  })
})
