<script setup lang="ts">
import { ref } from 'vue'
import { SEASONS, effects, newYear, season, setSeason, toggleEffects } from './season'
defineOptions({ inheritAttrs: false }) // two roots: the button takes the caller's classes
const dialog = ref<HTMLDialogElement>()
</script>
<template>
  <button
    v-bind="$attrs"
    class="season"
    type="button"
    aria-label="Change theme"
    title="Change theme"
    @click="dialog?.showModal()"
  >
    <svg
      width="20"
      height="20"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="1.65"
      stroke-linecap="round"
      stroke-linejoin="round"
      aria-hidden="true"
    >
      <path
        v-for="i in 6"
        :key="i"
        :transform="'rotate(' + 60 * i + ' 12 12)'"
        :d="newYear ? 'M12 8V4M12 1.5v.1' : 'M12 12V1M9 3l3 3 3-3'"
      />
    </svg>
  </button>
  <Teleport to="body">
    <dialog ref="dialog" aria-label="Theme settings" @click.self="dialog?.close()">
      <div>
        <button class="close" aria-label="Close settings" @click="dialog?.close()">×</button>
        <strong>Theme settings</strong>
        <p>Saved on this browser</p>
        <fieldset>
          <legend>Season</legend>
          <label v-for="s in SEASONS" :key="s.id">
            <input type="radio" name="season" :checked="season === s.id" @change="setSeason(s.id)" />
            {{ s.name }}
            <span class="swatch" aria-hidden="true"><b v-for="c in s.swatch" :key="c" :style="{ background: c }" /></span>
          </label>
        </fieldset>
        <button v-if="season !== 'none'" role="switch" :aria-checked="effects" @click="toggleEffects">
          {{ newYear ? 'Fireworks and confetti' : 'Falling snow' }}<i />
        </button>
      </div>
    </dialog>
  </Teleport>
</template>
<style scoped>
.season {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border: 1px solid color-mix(in srgb, currentColor 30%, transparent);
  border-radius: 50%;
  cursor: pointer;
}
.season:hover {
  background: #8ab7be40;
}
dialog {
  margin: auto;
  border-radius: 22px;
  background: #fff;
  color: #10343a;
  width: min(340px, 92vw);
  font: 16px var(--font-body);
}
dialog::backdrop {
  background: #001826aa;
}
dialog div {
  padding: 26px;
}
strong {
  font-size: 23px;
}
p {
  color: #546970;
  margin: 4px 0 18px;
}
button {
  cursor: pointer;
}
.close {
  float: right;
  font-size: 26px;
}
fieldset {
  margin: 0;
  padding: 0;
  border: 0;
}
legend {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
}
label {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 48px;
  border-top: 1px solid #dce6e8;
  cursor: pointer;
}
input {
  width: 18px;
  height: 18px;
  accent-color: #10343a;
}
.swatch {
  display: flex;
  margin-left: auto;
  overflow: hidden;
  border: 1px solid #0002;
  border-radius: 6px;
}
.swatch b {
  width: 14px;
  height: 20px;
}
[role='switch'] {
  display: flex;
  justify-content: space-between;
  width: 100%;
  padding: 14px 0;
  border-top: 1px solid #dce6e8;
}
i {
  background: #718085;
  border-radius: 20px;
  width: 40px;
  padding: 3px;
}
i:before {
  content: '';
  display: block;
  background: white;
  border-radius: 50%;
  width: 16px;
  height: 16px;
}
[aria-checked='true'] i {
  background: #08745c;
}
[aria-checked='true'] i:before {
  margin-left: auto;
}
</style>
