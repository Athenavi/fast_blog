<script lang="ts" setup>
/**
 * Columns 区块：多列容器，每列再渲染一组块（递归）。
 *
 * 嵌套深度由后端限制为 ≤2，所以这里的递归不会无限展开。
 * 列数用静态类映射（动态 `grid-cols-${n}` 会被生产构建剔除）。
 */
import type {ColumnsProps} from '@/api/modules/pageBuilder'

const props = defineProps<{ block: ColumnsProps }>()

const colsClass = computed(() => {
  const n = props.block.count
  if (n >= 4) return 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-4'
  if (n === 3) return 'grid-cols-1 sm:grid-cols-3'
  return 'grid-cols-1 sm:grid-cols-2'
})
</script>

<template>
  <div v-if="props.block.children.length" class="grid gap-6" :class="colsClass">
    <div v-for="(col, i) in props.block.children" :key="i" class="flex flex-col gap-4">
      <BlocksRenderer :blocks="col"/>
    </div>
  </div>
</template>
