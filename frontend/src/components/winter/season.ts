import { ref, watchEffect } from 'vue'

function preference(key: string) {
  const enabled = ref(true)
  try {
    enabled.value = localStorage.getItem(key) !== 'off'
  } catch {
    /* session only */
  }
  function toggle() {
    enabled.value = !enabled.value
    try {
      localStorage.setItem(key, enabled.value ? 'on' : 'off')
    } catch {
      /* session only */
    }
  }
  return [enabled, toggle] as const
}

export const [christmas, toggleChristmas] = preference('thimi.christmas')
export const [snow, toggleSnow] = preference('thimi.snow')
watchEffect(() => document.documentElement.classList.toggle('christmas', christmas.value))
