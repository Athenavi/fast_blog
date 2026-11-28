<script lang="ts" setup>
/**
 * Gallery 区块：图片网格。
 *
 * 列数由后端收敛到 1–4；用静态类映射而不是 `grid-cols-${n}`，
 * 否则动态类名在生产构建里会被剔除。
 */
import type {GalleryProps} from '@/api/modules/pageBuilder'

const props = defineProps<{ block: GalleryProps }>()

const colsClass = computed(() => {
  switch (props.block.columns) {
    case 1:
      return 'grid-cols-1'
    case 2:
      return 'grid-cols-2'
    case 4:
      return 'grid-cols-2 sm:grid-cols-4'
    default:
      return 'grid-cols-2 sm:grid-cols-3'
  }
})
</script>

<template>
  <div v-if="props.block.images.length" class="grid gap-4" :class="colsClass">
    <figure v-for="(img, i) in props.block.images" :key="`${img.url}-${i}`" class="flex flex-col gap-1.5">
      <img
        :src="img.url"
        :alt="img.alt"
        class="aspect-square h-auto w-full rounded-lg object-cover"
        loading="lazy"
        decoding="async"
      />
      <figcaption v-if="img.caption" class="text-center text-xs text-fg-muted">
        {{ img.caption }}
      </figcaption>
    </figure>
  </div>
</template>
