// @vitest-environment jsdom
import { describe, expect, it } from 'vitest'
import router from '../router'

// A second route with the same name silently replaces the first: a nested `work` once turned the public /work into a 404.
describe('public work pages', () => {
  it('resolves /work, a case study and the project workspace to their own routes', () => {
    expect(router.resolve('/work').name).toBe('work')
    expect(router.resolve('/work/some-project').name).toBe('work-detail')
    expect(router.resolve('/app/projects/3/work').name).toBe('workspace')
  })
})
