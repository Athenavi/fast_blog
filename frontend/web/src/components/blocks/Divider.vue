<script lang="ts" setup>
/**
 * Divider 区块：分隔线。`spacing` 是上下留白（px，后端限制 0–200）。
 */
import type {DividerProps} from '@/api/modules/pageBuilder'

const props = defineProps<{ block: DividerProps }>()
</script>

<template>
  <hr
    class="border-0 border-t border-border"
    :style="{marginTop: `${props.block.spacing}px`, marginBottom: `${props.block.spacing}px`}"
  />
</template>
