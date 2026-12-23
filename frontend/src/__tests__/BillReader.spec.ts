import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import BillForm from '../components/app/finance/BillForm.vue'
import api from '../api/api'

vi.mock('../api/api', () => ({ default: { post: vi.fn<() => Promise<unknown>>(), patch: vi.fn() } }))
const modalStub = { props: ['open'], template: '<div v-if="open"><slot /></div>' }
const READ = {
  found: true, error: '',
  fields: { bill_number: '1042', bill_date: '2025-12-20', party_name: 'Test Stationers', party_pan: '601234567',
    taxable_amount: '7500.00', vat_amount: '975.00', exempt_amount: '', description: 'Printer toner', in_company_name: true },
}

async function openWithPicture(read: unknown) {
  const wrapper = mount(BillForm, { props: { open: false, mode: 'mine' }, global: { stubs: { Modal: modalStub } } })
  await wrapper.setProps({ open: true })
  expect(wrapper.findAll('input:not([type=file])')).toHaveLength(0)  // only the picture to start with
  vi.mocked(api.post).mockResolvedValueOnce({ data: read })
  const input = wrapper.get('input[type=file]')
  Object.defineProperty(input.element, 'files', { value: [new File(['x'], 'bill.pdf', { type: 'application/pdf' })], configurable: true })
  await input.trigger('change')
  await flushPromises()
  return wrapper
}

afterEach(() => vi.clearAllMocks())

describe('Bill reader', () => {
  it('shows what Claude read as a short summary and submits it unchanged', async () => {
    const wrapper = await openWithPicture(READ)
    expect(vi.mocked(api.post).mock.calls[0]![0]).toBe('finance/my-bills/read/')
    expect(wrapper.text()).toContain('Test Stationers')
    expect(wrapper.text()).toContain('8,475.00')
    expect(wrapper.text()).toContain('Made out to the company')
    expect(wrapper.find('input[maxlength="60"]').exists()).toBe(false)  // fields stay folded away
    vi.mocked(api.post).mockResolvedValueOnce({ data: { id: 1, bill_number: '1042' } })
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    const [url, body] = vi.mocked(api.post).mock.calls[1]! as [string, FormData]
    expect(url).toBe('finance/my-bills/')
    expect([body.get('bill_number'), body.get('vat_amount'), body.get('bill_date'), body.has('kind')]).toEqual(['1042', '975.00', '2025-12-20', false])
    expect(wrapper.emitted('saved')).toHaveLength(1)
  })

  it('opens the fields when something could not be read', async () => {
    const wrapper = await openWithPicture({ ...READ, fields: { ...READ.fields, bill_number: '' } })
    expect(wrapper.text()).toContain("Couldn't read the bill number")
    expect(wrapper.find('input[maxlength="60"]').exists()).toBe(true)
  })

  it('falls back to the form when the picture is not a bill', async () => {
    const wrapper = await openWithPicture({ found: false, fields: {}, error: "That doesn't look like a bill." })
    expect(wrapper.text()).toContain("That doesn't look like a bill.")
    expect(wrapper.find('input[maxlength="200"]').exists()).toBe(true)
  })
})
