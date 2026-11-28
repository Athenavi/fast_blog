<script lang="ts" setup>
/**
 * 区块渲染器：把后端归一化过的 `blocks_data` 渲染成前台 DOM。
 *
 * **数据来源**：`GET /api/v3/content/page-builder/public/slug/{slug}`。
 * 后端已经做过归一化（未知类型丢弃、props 白名单、URL 协议校验、embed 域名白名单），
 * 所以这里拿到的 `block.type` 一定在 `SUPPORTED_BLOCKS` 里 —— 但仍然对未知类型做兜底丢弃，
 * 因为前后端可能短暂不同步（后端新增了类型、前端还没发版）。
 *
 * 组件名对应 `components/blocks/<Name>.vue` → Nuxt 自动注册为 `<BlocksName>`。
 */
import type {BlockType, PageBlock} from '@/api/modules/pageBuilder'

const props = defineProps<{ blocks: PageBlock[] }>()

/** 与后端 `SUPPORTED_BLOCKS` 一一对应；新增类型时两边一起改 */
const COMPONENT_BY_TYPE: Record<BlockType, string> = {
  hero: 'BlocksHero',
  richtext: 'BlocksRichtext',
  image: 'BlocksImage',
  gallery: 'BlocksGallery',
  cta: 'BlocksCta',
  video: 'BlocksVideo',
  embed: 'BlocksEmbed',
  columns: 'BlocksColumns',
  divider: 'BlocksDivider',
  spacer: 'BlocksSpacer',
}

/** 过滤掉本版本还认不出的类型（前端比后端旧时会出现） */
const known = computed(() =>
  props.blocks.filter((b): b is PageBlock => b.type in COMPONENT_BY_TYPE),
)

function componentFor(type: BlockType) {
  return resolveComponent(COMPONENT_BY_TYPE[type])
}
</script>

<template>
  <div v-if="known.length" class="flex flex-col gap-6">
    <component
      :is="componentFor(block.type as BlockType)"
      v-for="(block, index) in known"
      :key="`${block.type}-${block.id ?? index}`"
      :block="block.props"
    />
  </div>
</template>
