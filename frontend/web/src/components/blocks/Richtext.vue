<script lang="ts" setup>
/**
 * RichText 区块：Markdown 正文。
 *
 * **必须走 `renderMarkdown()`** —— 它内部是 marked + 白名单清洗（标签白名单、
 * 属性白名单、URL 协议校验、外链加 rel）。直接用 `v-html` 渲染原文等于把
 * 存储型 XSS 交给内容作者。
 */
import type {RichtextProps} from '@/api/modules/pageBuilder'
import {renderMarkdown} from '@/utils/markdown'

const props = defineProps<{ block: RichtextProps }>()

const html = computed(() => renderMarkdown(props.block.markdown))
</script>

<template>
  <div v-if="html" class="prose-content max-w-read" v-html="html"/>
</template>
