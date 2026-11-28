<script lang="ts" setup>
/**
 * Embed 区块：第三方播放器 `iframe`。
 *
 * 安全前提：`embed_url` 已被后端 `blocks.normalize_blocks()` 的域名白名单过滤
 * （youtube / vimeo / bilibili），非白名单站点整块被丢弃，前端拿不到。
 * 这里仍然叠一层 `sandbox` + `referrerpolicy`，纵深防御。
 */
import type {EmbedProps} from '@/api/modules/pageBuilder'

const props = defineProps<{ block: EmbedProps }>()

const aspectClass = computed(() => {
  switch (props.block.aspect) {
    case '4/3':
      return 'aspect-[4/3]'
    case '1/1':
      return 'aspect-square'
    default:
      return 'aspect-video'
  }
})
</script>

<template>
  <figure v-if="props.block.embed_url" class="flex flex-col gap-2">
    <div class="overflow-hidden rounded-xl bg-black" :class="aspectClass">
      <iframe
        :src="props.block.embed_url"
        :title="props.block.title || 'embedded video'"
        class="h-full w-full border-0"
        loading="lazy"
        referrerpolicy="strict-origin-when-cross-origin"
        sandbox="allow-scripts allow-same-origin allow-presentation allow-popups"
        allow="accelerometer; encrypted-media; gyroscope; picture-in-picture"
        allowfullscreen
      />
    </div>
    <figcaption v-if="props.block.title" class="text-center text-sm text-fg-muted">
      {{ props.block.title }}
    </figcaption>
  </figure>
</template>
