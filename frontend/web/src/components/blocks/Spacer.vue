<script lang="ts" setup>
/**
 * Spacer 区块：纯留白。`height` 是 px（后端限制 1–400）。
 *
 * 用 `aria-hidden` + 空 div：读屏软件不应把纯留白念成有意义的内容。
 */
import type {SpacerProps} from '@/api/modules/pageBuilder'

const props = defineProps<{ block: SpacerProps }>()
</script>

<template>
  <div aria-hidden="true" :style="{height: `${props.block.height}px`}"/>
</template>
