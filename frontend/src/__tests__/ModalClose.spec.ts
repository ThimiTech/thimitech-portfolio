import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import Modal from '../components/app/ui/Modal.vue'
import { onlyOverlayChanged } from '../router/scroll'

describe('onlyOverlayChanged (router scroll)', () => {
  const at = (path: string, query: Record<string, string> = {}, hash = '') => ({ path, query, hash })

  it('keeps the scroll position when only the issue panel opens, closes or switches', () => {
    expect(onlyOverlayChanged(at('/app/projects/1/work/backlog', { issue: 'PORT-2' }), at('/app/projects/1/work/backlog'))).toBe(true)
    expect(onlyOverlayChanged(at('/app/projects/1/work/backlog'), at('/app/projects/1/work/backlog', { issue: 'PORT-2' }))).toBe(true)
    expect(onlyOverlayChanged(at('/p', { tab: 'Docs', issue: 'A-1' }), at('/p', { tab: 'Docs', issue: 'A-2' }))).toBe(true)
  })

  it('scrolls as before for any other change', () => {
    expect(onlyOverlayChanged(at('/app/projects/1/work/board', { issue: 'A-1' }), at('/app/projects/1/work/backlog'))).toBe(false)
    expect(onlyOverlayChanged(at('/p', { tab: 'Docs' }), at('/p', { tab: 'Notes' }))).toBe(false)
    expect(onlyOverlayChanged(at('/p', { tab: 'Docs', issue: 'A-1' }), at('/p'))).toBe(false)
    expect(onlyOverlayChanged(at('/p', {}, '#x'), at('/p'))).toBe(false)
  })
})

describe('Modal close guard', () => {
  afterEach(() => {
    document.body.innerHTML = ''
  })
  const open = (beforeClose?: (reason: string) => boolean | Promise<boolean>) =>
    mount(Modal, { props: { open: true, title: 'Issue', beforeClose }, slots: { default: '<input aria-label="field" />' }, attachTo: document.body })
  const backdrop = () => document.querySelector<HTMLElement>('[role="dialog"]')!.parentElement!

  it('closes on a click outside when there is no guard', async () => {
    const w = open()
    backdrop().dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
    backdrop().dispatchEvent(new MouseEvent('click', { bubbles: true }))
    expect(w.emitted('close')).toHaveLength(1)
    w.unmount()
  })

  it('ignores a drag that starts inside the dialog and ends outside it', async () => {
    const w = open()
    document.querySelector('input')!.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
    backdrop().dispatchEvent(new MouseEvent('click', { bubbles: true }))
    expect(w.emitted('close')).toBeUndefined()
    w.unmount()
  })

  it('asks the guard with the reason and only closes when it agrees', async () => {
    const guard = vi.fn<(reason: string) => Promise<boolean>>().mockResolvedValueOnce(false).mockResolvedValueOnce(true)
    const w = open(guard)
    backdrop().dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
    backdrop().dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await flushPromises()
    expect(guard).toHaveBeenLastCalledWith('backdrop')
    expect(w.emitted('close')).toBeUndefined()

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await flushPromises()
    expect(guard).toHaveBeenLastCalledWith('escape')
    expect(w.emitted('close')).toHaveLength(1)
    w.unmount()
  })
})
