/**
 * 页面搭建接口（/api/v3/content/page-builder，content 域）
 *
 * 区块契约的**权威定义在后端** `src/api/v3/modules/content/page_builder/blocks.py`：
 * `SUPPORTED_BLOCKS` 的 10 种类型、每种的 props 白名单、URL 协议与数值范围都由后端
 * `normalize_blocks()` 保证。这里的类型是它在 TS 侧的镜像 —— 两边改动要同步，
 * 后端有 `tests/test_v3_page_builder_blocks.py` 钉住契约，前端靠 `npm run type-check`。
 *
 * 渲染端不要把这些 props 拼成 HTML：`richtext.markdown` 走 `utils/markdown.ts` 的
 * `renderMarkdown()`（marked + 白名单清洗），其余字段一律当纯文本插值。
 */

import http from '../request'
import type {PageQuery} from '../types'

/** 后端 `SUPPORTED_BLOCKS` 的顺序 */
export type BlockType =
  | 'hero'
  | 'richtext'
  | 'image'
  | 'gallery'
  | 'cta'
  | 'video'
  | 'embed'
  | 'columns'
  | 'divider'
  | 'spacer'

export type BlockAlign = 'left' | 'center' | 'right'
export type ButtonStyle = 'primary' | 'secondary' | 'ghost'

export interface BlockImage {
  url: string
  alt: string
  caption: string
}

export interface HeroProps {
  title: string
  subtitle: string
  background_image: string
  align: BlockAlign
  cta_text: string
  cta_url: string
}

export interface RichtextProps {
  /** Markdown 源码（不是 HTML） */
  markdown: string
}

export interface ImageProps {
  url: string
  alt: string
  caption: string
  align: BlockAlign
  /** 0 = 自适应；1–100 = 占容器宽度百分比 */
  width: number
}

export interface GalleryProps {
  images: BlockImage[]
  columns: number
}

export interface CtaProps {
  title: string
  text: string
  button_text: string
  button_url: string
  style: ButtonStyle
}

export interface VideoProps {
  url: string
  poster: string
  autoplay: boolean
  loop: boolean
  muted: boolean
}

export interface EmbedProps {
  /** 只可能是 youtube / vimeo / bilibili（后端白名单） */
  embed_url: string
  title: string
  aspect: string
}

export interface ColumnsProps {
  count: number
  /** 每列一个块数组（嵌套深度 ≤2，由后端限制） */
  children: PageBlock[][]
}

export interface DividerProps {
  spacing: number
}

export interface SpacerProps {
  height: number
}

interface BlockOf<T extends BlockType, P> {
  type: T
  /** 块级稳定标识（后端归一化时保留，前端用作 :key 的补充） */
  id: string | null
  props: P
}

export type PageBlock =
  | BlockOf<'hero', HeroProps>
  | BlockOf<'richtext', RichtextProps>
  | BlockOf<'image', ImageProps>
  | BlockOf<'gallery', GalleryProps>
  | BlockOf<'cta', CtaProps>
  | BlockOf<'video', VideoProps>
  | BlockOf<'embed', EmbedProps>
  | BlockOf<'columns', ColumnsProps>
  | BlockOf<'divider', DividerProps>
  | BlockOf<'spacer', SpacerProps>

export interface PageBuilderItem {
  id: number
  title?: string | null
  slug?: string | null
  blocks_data: PageBlock[]
  template_name?: string | null
  is_published: boolean
  created_at?: string | null
  updated_at?: string | null
}

export interface PageBuilderQuery extends PageQuery {
  is_published?: boolean
}

export interface PageBuilderPayload {
  title: string
  slug?: string
  /**
   * 写入端**故意宽松**：编辑器允许手填任意 type/props，后端 `normalize_blocks()`
   * 会在落库前归一化（丢弃未知类型/字段、校验 URL 协议、收敛数值）。
   * 读取端（`PageBuilderItem`）才是契约化的 `PageBlock[]`。
   */
  blocks_data: Array<Record<string, unknown>>
  template_name?: string | null
  is_published?: boolean
}

export const pageBuilderApi = {
  list: (params?: PageBuilderQuery) => http.page<PageBuilderItem>('/content/page-builder', params),

  create: (data: PageBuilderPayload) => http.post<PageBuilderItem>('/content/page-builder', data),

  detail: (id: number) => http.get<PageBuilderItem>(`/content/page-builder/${id}`),

  /** 更新（契约约定 PUT 不携带 slug：slug 创建后锁定） */
  update: (id: number, data: Partial<Omit<PageBuilderPayload, 'slug'>>) =>
    http.put<PageBuilderItem>(`/content/page-builder/${id}`, data),

  remove: (id: number) => http.delete<null>(`/content/page-builder/${id}`),

  publish: (id: number, is_published: boolean) =>
    http.post<PageBuilderItem>(`/content/page-builder/${id}/publish`, {is_published}),

  /**
   * 公开读（无鉴权）：前台 `/p/[slug]` 的数据源。
   * 未发布或不存在都由后端返回 404 —— 前端据此回落到 `content/page`。
   */
  publicBySlug: (slug: string) =>
    http.get<PageBuilderItem>(`/content/page-builder/public/slug/${encodeURIComponent(slug)}`),
}
