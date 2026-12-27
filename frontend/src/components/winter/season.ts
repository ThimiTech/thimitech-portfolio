import { computed, ref, watchEffect } from 'vue'

/** The seasonal look, on top of whichever workspace palette is chosen. One at a time, remembered per browser. */
export const SEASONS = [
  { id: 'newyear', name: 'New Year', hint: 'Midnight plum, gold and fireworks.', swatch: ['#1a0e30', '#ffc94d', '#a8195c', '#f8f4fa'] },
  { id: 'christmas', name: 'Christmas', hint: 'Pine green, red and falling snow.', swatch: ['#032830', '#d62641', '#086554', '#eff7f6'] },
  { id: 'none', name: 'No season', hint: 'The standard Thimi Tech look.', swatch: ['#0a1440', '#1d4fd7', '#36508a', '#f4f7fc'] },
] as const
export type Season = (typeof SEASONS)[number]['id']
const KEY = 'thimi.season'
const EFFECTS = 'thimi.snow'

function load(key: string) {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}
function save(key: string, value: string) {
  try {
    localStorage.setItem(key, value)
  } catch {
    /* session only */
  }
}
function initial(): Season {
  const saved = SEASONS.find((s) => s.id === load(KEY))
  if (saved) return saved.id
  // Whoever switched the Christmas theme off asked for the plain look: don't bring a season back on them.
  return load('thimi.christmas') === 'off' ? 'none' : 'newyear'
}

export const season = ref<Season>(initial())
export const christmas = computed(() => season.value === 'christmas')
export const newYear = computed(() => season.value === 'newyear')
export function setSeason(id: Season) {
  season.value = id
  save(KEY, id)
}

/** Falling snow, or fireworks and confetti. */
export const effects = ref(load(EFFECTS) !== 'off')
export function toggleEffects() {
  effects.value = !effects.value
  save(EFFECTS, effects.value ? 'on' : 'off')
}

watchEffect(() => {
  const { classList } = document.documentElement
  classList.toggle('christmas', christmas.value)
  classList.toggle('newyear', newYear.value)
})
