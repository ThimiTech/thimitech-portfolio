<script setup lang="ts">
import { reactive, ref } from 'vue'
import { isAxiosError } from 'axios'
import api from '../../api/api'
import { useSite } from './site'

const { site } = useSite()

// `website` is a honeypot: people never see it, bots fill it, the API quietly drops those.
const form = reactive({ name: '', email: '', company: '', phone: '', message: '', website: '' })
const dataSource = ref('')
const deadline = ref('')
const sending = ref(false)
const sent = ref(false)
const error = ref('')

async function send() {
  error.value = ''
  sending.value = true
  try {
    const message = [form.message, dataSource.value && 'Available data — '+dataSource.value, deadline.value && 'Timing — '+deadline.value].filter(Boolean).join('\n')
    await api.post('inquiries/', {...form,message})
    sent.value = true
  } catch (e) {
    const res = isAxiosError(e) ? e.response : undefined
    const first = res?.data && typeof res.data === 'object' ? Object.entries(res.data as Record<string, unknown>)[0] : undefined
    const detail = Array.isArray(first?.[1]) ? String(first[1][0]) : ''
    error.value =
      res?.status === 429
        ? 'That is a lot of messages in a short time. Please try again in a while, or email us.'
        : res?.status === 400 && first
          ? `${first[0]}: ${detail}`
          : `We could not send that. Please try again, or email ${site.value.email}.`
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <section id="contact" class="contact daylight" aria-labelledby="contact-title">
    <div class="wrap grid">
      <div>
        <h2 id="contact-title">Let’s put it on the map.</h2>
        <p class="intro">
          Where does your team lose time between collecting data and making a decision? Share one example without sending sensitive records. We’ll reply within two working days.
        </p>
        <dl class="details">
          <div><dt>Email</dt><dd><a :href="`mailto:${site.email}`">{{ site.email }}</a></dd></div>
          <div v-if="site.phone"><dt>Phone</dt><dd><a :href="`tel:${site.phone.replace(/\s+/g, '')}`">{{ site.phone }}</a></dd></div>
          <div><dt>Studio</dt><dd>{{ site.address }}</dd></div>
        </dl>
      </div>

      <div v-if="sent" class="done" role="status">
        <p class="done-title">Thank you, {{ form.name.split(' ')[0] }}.</p>
        <p>Someone from the team will reply to {{ form.email }} within two working days.</p>
      </div>
      <form v-else @submit.prevent="send">
        <label class="f">
          <span>Your name</span>
          <input v-model.trim="form.name" required maxlength="120" autocomplete="name" />
        </label>
        <label class="f">
          <span>Email</span>
          <input v-model.trim="form.email" type="email" required autocomplete="email" />
        </label>
        <label class="f">
          <span>Organisation <i>optional</i></span>
          <input v-model.trim="form.company" maxlength="160" autocomplete="organization" />
        </label>
        <label class="f">
          <span>Phone <i>optional</i></span>
          <input v-model.trim="form.phone" type="tel" maxlength="30" autocomplete="tel" />
        </label>
        <label class="f wide">
          <span>What are you working on?</span>
          <textarea v-model.trim="form.message" rows="4" placeholder="We spend two days reconciling survey points before each site report." required minlength="10" maxlength="4600" />
        </label>
        <label class="f"><span>Available data <i>optional</i></span><input v-model.trim="dataSource" maxlength="180" placeholder="GPS points, scans, spreadsheets"/></label>
        <label class="f"><span>Timing <i>optional</i></span><input v-model.trim="deadline" maxlength="120" placeholder="Before our next field season"/></label>
        <label class="trap" aria-hidden="true">
          Website
          <input v-model="form.website" tabindex="-1" autocomplete="off" />
        </label>
        <p v-if="error" class="err wide" role="alert">{{ error }}</p>
        <button type="submit" class="btn btn-solid wide" :disabled="sending">
          {{ sending ? 'Sending…' : 'Send message' }}
        </button>
      </form>
    </div>
  </section>
</template>

<style scoped>
.contact {
  padding-block: clamp(64px, 8.5vw, 124px) clamp(88px, 12vw, 170px);
}
.grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.25fr);
  gap: clamp(36px, 6vw, 96px);
}
h2 {
  margin: 0 0 18px;
}
.intro {
  max-width: 44ch;
}
.details {
  display: grid;
  gap: 18px;
  margin: 36px 0 0;
}
.details dt {
  font-size: 15px;
  color: var(--dim);
}
.details dd {
  margin: 2px 0 0;
  font-size: 18px;
  font-weight: 600;
}
.details a {
  color: var(--fg);
  text-underline-offset: 0.22em;
}

form {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-content: start;
  align-self: start;
  gap: 20px;
}
.wide {
  grid-column: 1 / -1;
}
.trap {
  position: absolute;
  left: -9999px;
}
.err {
  margin: 0;
  color: var(--error);
}
button.wide {
  justify-self: start;
}

.done {
  align-self: center;
  font-size: 18px;
  line-height: 1.55;
  color: var(--dim);
}
.done p {
  margin: 0;
}
.done .done-title {
  margin-bottom: 10px;
  font-family: var(--font-headline);
  font-size: clamp(30px, 3.4vw, 52px);
  font-weight: 700;
  line-height: 1.1;
  color: var(--fg);
}

@media (max-width: 860px) {
  .grid,
  form {
    grid-template-columns: minmax(0, 1fr);
  }
  button.wide {
    justify-self: stretch;
  }
}
</style>
