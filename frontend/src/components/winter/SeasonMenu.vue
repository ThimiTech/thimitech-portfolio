<script setup lang="ts">
import { ref } from 'vue'
import { christmas, toggleChristmas, snow, toggleSnow } from './season'
const dialog = ref<HTMLDialogElement>()
</script>
<template>
  <button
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
        d="M12 12V1M9 3l3 3 3-3"
      />
    </svg>
  </button>
  <Teleport to="body">
    <dialog ref="dialog" aria-label="Theme settings" @click.self="dialog?.close()">
      <div>
        <button class="close" aria-label="Close settings" @click="dialog?.close()">×</button>
        <strong>Theme settings</strong>
        <p>Saved on this browser</p>
        <button role="switch" :aria-checked="christmas" @click="toggleChristmas">
          Christmas theme<i />
        </button>
        <button v-if="christmas" role="switch" :aria-checked="snow" @click="toggleSnow">
          Falling snow<i />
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
