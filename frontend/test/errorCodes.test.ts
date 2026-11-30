/**
 * Error-code mirror tests: the TypeScript constants in
 * src/js/api/errorCodes.ts must equal the codes the backend registry
 * (src/whatsthedamage/api/error_codes.py) emits. The checked-in
 * fixture is generated from the backend registry; a backend pytest
 * fails when the fixture goes stale, so both halves of the monorepo
 * gate this parity. The source scan keeps hard-coded code literals
 * out of production code, so the mirror stays the single source the
 * request transport branches on.
 * @module test/errorCodes
 */

import { readFileSync, readdirSync, statSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, it, expect } from 'vitest';
import { ErrorCode, type ErrorCodeValue } from '../src/js/api/errorCodes';
import backendCodes from './fixtures/error-codes.json';

const fixture: string[] = backendCodes as string[];

const SRC_DIR = join(dirname(fileURLToPath(import.meta.url)), '..', 'src');
const MIRROR_FILE = join(SRC_DIR, 'js', 'api', 'errorCodes.ts');

/**
 * Recursively list the production source files under a directory
 * @param dir - Directory to scan
 * @returns Absolute paths of all .ts/.js/.vue files
 */
function listSourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((entry) => {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) {
      return listSourceFiles(full);
    }
    return /\.(ts|js|vue)$/.test(entry) ? [full] : [];
  });
}

describe('errorCodes mirror', () => {
  it('contains exactly the backend registry codes', () => {
    const mirror = Object.values(ErrorCode).sort();
    const expected = [...fixture].sort();
    expect(mirror).toEqual(expected);
  });

  it('has no duplicate codes', () => {
    const mirror = Object.values(ErrorCode);
    expect(new Set(mirror).size).toBe(mirror.length);
  });

  it('maps every member name to its own value', () => {
    for (const [name, value] of Object.entries(ErrorCode)) {
      expect(value).toBe(name);
    }
  });

  it('keeps error-code literals out of production source', () => {
    // The mirror is the single source of the literals; every other
    // production file must consume it instead of hard-coding a code
    // (e.g. the CSRF retry branch in js/api/request.ts).
    const codes: ErrorCodeValue[] = Object.values(ErrorCode);
    const files = listSourceFiles(SRC_DIR).filter((file) => file !== MIRROR_FILE);
    expect(files.length).toBeGreaterThan(0);

    for (const file of files) {
      const source = readFileSync(file, 'utf-8');
      for (const code of codes) {
        expect(source, `${file} hard-codes the error code ${code}`).not.toContain(`'${code}'`);
        expect(source, `${file} hard-codes the error code ${code}`).not.toContain(`"${code}"`);
      }
    }
  });
});
