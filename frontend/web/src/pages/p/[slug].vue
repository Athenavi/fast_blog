<script lang="ts" setup>
/**
 * 独立页面（按 slug）
 *
 * 两条数据源，**优先级：搭建页面 → 普通页面**：
 *
 * 1. `GET /api/v3/content/page-builder/public/slug/{slug}` —— 后台「页面构建器」产出的
 *    区块化页面，用 `<BlocksRenderer>` 逐块渲染（后端已归一化，见 blocks.py）
 * 2. `GET /api/v3/content/page/public/slug/{slug}` —— 后台「页面」产出的整段 HTML，
 *    适合「关于」「隐私政策」这类静态页
 *
 * 两张表的 slug 空间彼此独立，同名时搭建页面优先。两者都查不到才 404。
 *
 * `apiGet` 失败返回 `null`（不抛错），所以未命中的查询不会污染页面错误态。
 */
import type {PageBuilderItem} from '@/api/modules/pageBuilder'
import type {PageItem} from '@/types/content'

const {t} = useI18n()
const route = useRoute()
const slug = String(route.params.slug)

const {data: built} = await useAsyncData(`pb-${slug}`, () =>
  apiGet<PageBuilderItem>(`/content/page-builder/public/slug/${encodeURIComponent(slug)}`),
)

const {data: page} = await useAsyncData(`page-${slug}`, async () => {
  // 已命中搭建页面就不再打第二个请求
  if (built.value) return null
  return await apiGet<PageItem>(`/content/page/public/slug/${encodeURIComponent(slug)}`)
})

if (!built.value && !page.value) {
  throw createError({statusCode: 404, statusMessage: t('page.notFoundOrUnpublished')})
}

useSeoMeta({
  title: () => built.value?.title || page.value?.title || t('page.titleFallback'),
  description: () => page.value?.summary || '',
})
</script>

<template>
  <article
    v-if="built"
    class="mx-auto max-w-read px-4 py-12"
  >
    <h1
      v-if="built.title"
      class="mb-8 text-2xl font-bold leading-tight tracking-tight text-fg sm:text-3xl"
    >
      {{ built.title }}
    </h1>
    <BlocksRenderer :blocks="built.blocks_data"/>
  </article>

  <article v-else class="mx-auto max-w-read px-4 py-12">
    <h1 class="text-2xl font-bold leading-tight tracking-tight text-fg sm:text-3xl">
      {{ page?.title }}
    </h1>
    <p v-if="page?.summary" class="mt-3 text-fg-muted">{{ page.summary }}</p>

    <!-- eslint-disable-next-line vue/no-v-html -- 正文已在后端渲染管线净化（page_service._public_out） -->
    <div class="prose-content mt-8" v-html="page?.content || `<p>${t('site.noContent')}</p>`"/>
  </article>
</template>
