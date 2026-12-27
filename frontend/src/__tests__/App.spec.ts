import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import App from '../App.vue'
import LandingPage from '../pages/LandingPage.vue'
import NewLandingPage from '../pages/NewLandingPage.vue'
import api from '../api/api'
import { setSeason } from '../components/winter/season'

vi.mock('../api/api', () => ({ default: { get: vi.fn<() => Promise<unknown>>() } }))

const PROJECT = {
  id: 1,
  name: 'Bagmati Geospatial Data Center',
  subtitle: 'Data management',
  description: 'A centralised spatial data platform.',
  image: null,
  url: '',
}

const CASE = { slug: 'flood-atlas', name: 'Bagmati Flood Atlas', key: 'BFA', tagline: 'Flood risk by ward.', cover: null, tech: ['PostGIS'], start_date: '2025-03-01', published_at: null }

beforeEach(() => {
  vi.mocked(api.get).mockImplementation(async (url) => ({
    data: url === 'projects/' ? [PROJECT] : url === 'pm/public/' ? [CASE] : [],
  }))
})

describe('Public portfolio', () => {
  it.each([
    ['/classic', 'Turning Geographic Data into Digital Solutions.', 'See our work', '#projects'],
    ['/', 'Happy New Year from Thimi.', 'Explore our work', '/#projects'],
  ])('renders the correct public design at %s', async (path, heading, workLink, workHref) => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/', component: NewLandingPage }, { path: '/classic', component: LandingPage }],
    })
    await router.push(path)
    const wrapper = mount(App, {
      global: { plugins: [router], stubs: { GlobeScene: true } },
    })
    await flushPromises()
    expect(wrapper.findAll('h1')).toHaveLength(1)
    expect(wrapper.find('h1').text()).toBe(heading)
    // Services are frontend content — no API call involved.
    expect(wrapper.text()).toContain('WebGIS Development & Geospatial Solutions')
    expect(wrapper.text()).toContain('Data Analytics & Business Intelligence')
    expect(
      wrapper.findAll(`a[href="${workHref}"]`).some((a) => a.text().includes(workLink)),
    ).toBe(true)
    wrapper.unmount()
  })
  it('shows the standard page, with its own h1, when the season is off', async () => {
    setSeason('none')
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: NewLandingPage }] })
    await router.push('/')
    const wrapper = mount(App, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.findAll('h1').map((h) => h.text())).toEqual(['From place to possibility.'])
    expect(wrapper.find('.newyear-hero').exists()).toBe(false)
    expect(wrapper.findAll('#home')).toHaveLength(1)
    setSeason('newyear')
    await flushPromises()
    expect(wrapper.findAll('h1').map((h) => h.text())).toEqual(['Happy New Year from Thimi.'])
    expect(wrapper.findAll('#home')).toHaveLength(1)
    wrapper.unmount()
  })
  it('keeps section links and skip link on the home page', async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/', component: NewLandingPage }],
    })
    await router.push('/')
    const wrapper = mount(App, {
      global: { plugins: [router], stubs: { GlobeScene: true } },
    })
    await flushPromises()
    expect(wrapper.find('a[href="#main-content"]').exists()).toBe(true)
    expect(wrapper.find('a[href="/#contact"]').exists()).toBe(true)
    expect(wrapper.find('a[href="/#projects"]').exists()).toBe(true)
    expect(wrapper.find('a[href^="/new"]').exists()).toBe(false)
    wrapper.unmount()
  })
  it('fills the home page from the backend: published case studies and the founder, no team grid', async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/', component: NewLandingPage }],
    })
    await router.push('/')
    const wrapper = mount(App, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('#projects a[href="/work/flood-atlas"]').text()).toContain('Bagmati Flood Atlas')
    expect(wrapper.find('#mission').text()).toContain('Ravi Prajapati')
    expect(wrapper.find('#team').exists()).toBe(false)
    // every anchor the bar and footer link to still exists
    for (const id of ['home', 'services', 'projects', 'mission', 'hiring', 'contact']) expect(wrapper.find(`#${id}`).exists()).toBe(true)
    wrapper.unmount()
  })
  it('shows a retry when the project list fails to load', async () => {
    vi.mocked(api.get).mockRejectedValueOnce(new Error('offline'))
    const { default: Projects } = await import('../components/Projects.vue')
    const wrapper = mount(Projects, {
      // renderStubDefaultSlot keeps the project name (inside RouterLink) in the output
      global: { stubs: { RouterLink: true }, renderStubDefaultSlot: true },
    })
    await flushPromises()
    expect(wrapper.find('[role="alert"]').text()).toContain('couldn’t load our projects')
    await wrapper.find('button').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Bagmati Geospatial Data Center')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
