<script lang="ts" setup>
/**
 * Hero 区块：首屏大标题 + 副标题 + 可选背景图 + 可选 CTA。
 *
 * props 由后端 `blocks.normalize_blocks()` 归一化过（长度截断、align 枚举、
 * URL 只放行 http(s)/站内相对路径），这里只做插值，不拼 HTML。
 */
import type {HeroProps} from '@/api/modules/pageBuilder'

const props = withDefaults(defineProps<{ block: HeroProps }>(), {})

const alignClass = computed(() => {
  if (props.block.align === 'left') return 'text-left items-start'
  if (props.block.align === 'right') return 'text-right items-end'
  return 'text-center items-center'
})
</script>

<template>
  <section
    class="relative flex min-h-[22rem] flex-col justify-center overflow-hidden rounded-2xl px-6 py-16 sm:px-12"
    :class="alignClass"
  >
    <img
      v-if="props.block.background_image"
      :src="props.block.background_image"
      alt=""
      aria-hidden="true"
      class="absolute inset-0 -z-10 h-full w-full object-cover"
      loading="eager"
      decoding="async"
    />
    <div v-if="props.block.background_image" class="absolute inset-0 -z-10 bg-black/45"/>

    <div class="flex max-w-3xl flex-col gap-4" :class="alignClass">
      <h1
        v-if="props.block.title"
        class="text-3xl font-bold leading-tight tracking-tight sm:text-4xl"
        :class="props.block.background_image ? 'text-white' : 'text-fg'"
      >
        {{ props.block.title }}
      </h1>
      <p
        v-if="props.block.subtitle"
        class="text-base sm:text-lg"
        :class="props.block.background_image ? 'text-white/85' : 'text-fg-muted'"
      >
        {{ props.block.subtitle }}
      </p>
      <NuxtLink
        v-if="props.block.cta_text && props.block.cta_url"
        :to="props.block.cta_url"
        class="mt-2 inline-flex w-fit items-center rounded-lg bg-brand px-5 py-2.5 text-sm font-medium text-white transition hover:bg-brand-strong"
      >
        {{ props.block.cta_text }}
      </NuxtLink>
    </div>
  </section>
</template>
