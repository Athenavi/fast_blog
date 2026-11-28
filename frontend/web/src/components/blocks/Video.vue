<script lang="ts" setup>
/**
 * Video 区块：原生 `<video>`（mp4/webm）。
 *
 * 不是 `iframe` —— 外部平台视频请用 Embed 区块（后端对 iframe 有域名白名单）。
 * `autoplay` 时强制 `muted`（浏览器策略：不静音会被拦截），`playsinline` 保证 iOS 不强制全屏。
 */
import type {VideoProps} from '@/api/modules/pageBuilder'

const props = defineProps<{ block: VideoProps }>()
</script>

<template>
  <figure v-if="props.block.url" class="overflow-hidden rounded-xl">
    <video
      :src="props.block.url"
      :poster="props.block.poster || undefined"
      :controls="true"
      :autoplay="props.block.autoplay"
      :loop="props.block.loop"
      :muted="props.block.autoplay ? true : props.block.muted"
      playsinline
      preload="metadata"
      class="h-auto w-full bg-black"
    />
  </figure>
</template>
