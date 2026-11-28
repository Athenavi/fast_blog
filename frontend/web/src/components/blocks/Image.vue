<script lang="ts" setup>
/**
 * Image 区块：单图 + 可选说明。
 *
 * `width` 是占容器宽度百分比（0=自适应）；用 style 而非 Tailwind 类拼接，
 * 避免动态类名被 PurgeCSS 清掉。
 */
import type {ImageProps} from '@/api/modules/pageBuilder'

const props = defineProps<{ block: ImageProps }>()

const alignClass = computed(() => {
  if (props.block.align === 'left') return 'mr-auto'
  if (props.block.align === 'right') return 'ml-auto'
  return 'mx-auto'
})

const widthStyle = computed(() =>
  props.block.width > 0 ? {maxWidth: `${props.block.width}%`} : {maxWidth: '100%'},
)
</script>

<template>
  <figure v-if="props.block.url" class="flex flex-col gap-2">
    <img
      :src="props.block.url"
      :alt="props.block.alt"
      class="h-auto rounded-lg"
      :class="alignClass"
      :style="widthStyle"
      loading="lazy"
      decoding="async"
    />
    <figcaption
      v-if="props.block.caption"
      class="text-center text-sm text-fg-muted"
    >
      {{ props.block.caption }}
    </figcaption>
  </figure>
</template>
