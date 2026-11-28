<script lang="ts" setup>
/**
 * CTA 区块：行动号召条（标题 + 说明 + 按钮）。
 */
import type {CtaProps} from '@/api/modules/pageBuilder'

const props = defineProps<{ block: CtaProps }>()

const buttonClass = computed(() => {
  switch (props.block.style) {
    case 'secondary':
      return 'bg-bg-subtle text-fg ring-1 ring-border hover:bg-bg'
    case 'ghost':
      return 'text-brand hover:underline'
    default:
      return 'bg-brand text-white hover:bg-brand-strong'
  }
})
</script>

<template>
  <section class="flex flex-col items-center gap-3 rounded-2xl bg-bg-subtle px-6 py-10 text-center">
    <h2 v-if="props.block.title" class="text-xl font-semibold text-fg sm:text-2xl">
      {{ props.block.title }}
    </h2>
    <p v-if="props.block.text" class="max-w-xl text-sm text-fg-muted">
      {{ props.block.text }}
    </p>
    <NuxtLink
      v-if="props.block.button_text && props.block.button_url"
      :to="props.block.button_url"
      class="mt-1 inline-flex items-center rounded-lg px-5 py-2.5 text-sm font-medium transition"
      :class="buttonClass"
    >
      {{ props.block.button_text }}
    </NuxtLink>
  </section>
</template>
