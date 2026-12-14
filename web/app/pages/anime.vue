<script setup lang="ts">
import { animeGardenSearch } from '@/api/animeGarden'
import AppLoadingOverlay from '@/components/AppLoadingOverlay.vue'
import SearchResultRow from '@/components/SearchResultRow.vue'
import ResourceMeta from '@/components/ResourceMeta.vue'
import AppEmpty from '@/components/AppEmpty.vue'
import AppPagination from '@/components/AppPagination.vue'
import ResourceDetail from '@/components/ResourceDetail.vue'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Badge } from '@/components/ui/badge'
import { ExternalLink, Magnet, X, ArrowUpDown, Search, Tag, HardDrive, Captions, User, Clock, Clapperboard } from 'lucide-vue-next'

const route = useRoute()
const router = useRouter()

// 响应式状态与配置
const loading = ref(false)
const items = ref<API.AnimeGardenResource[]>([])
const open = ref(false)
const selected = ref<API.AnimeGardenResource | null>(null)
const errMsg = ref<string | null>(null)
const FANSUB_TAGS_KEY = 'anime_fansub_tags'
const customFansubTags = ref<string[]>([])
const customFansubInput = ref('')
const selectedFansub = ref('')
const page = computed({
  get: () => Math.max(1, Number(route.query.page) || 1),
  set: (value: number) => {
    void router.push({
      path: route.path,
      query: { ...route.query, page: value > 1 ? String(value) : undefined },
    })
  },
})
const pageSize = 20
// API 声称已完成 —— 仅供参考，分页判断主要靠 hasMore（不信任 API 的 complete 字段）
const apiComplete = ref(true)
// 搜索词是否被后端智能优化（如分词/回退）
const queryModified = ref(false)
const queryUsed = ref('')
const inputKeyword = ref('')

// ---- 排序 ----
type SortField = 'date' | 'size' | 'title'
type SortOrder = 'asc' | 'desc'
const SORT_OPTIONS: { field: SortField; label: string }[] = [
  { field: 'date', label: '时间' },
  { field: 'size', label: '大小' },
  { field: 'title', label: '标题' },
]
const sortField = ref<SortField | null>(null)
const sortOrder = ref<SortOrder>('desc')

function toggleSort(field: SortField) {
  if (sortField.value === field) {
    // 同一字段：切换升序/降序/取消
    if (sortOrder.value === 'desc') {
      sortOrder.value = 'asc'
    } else {
      sortField.value = null
      sortOrder.value = 'desc'
    }
  } else {
    sortField.value = field
    sortOrder.value = 'desc'
  }
}

/** 当前排序后的列表（不影响原始 items，也不用 computed 避免每帧重建） */
const sortedItems = computed(() => {
  const list = [...items.value]
  const field = sortField.value
  if (!field) return list

  const dir = sortOrder.value === 'asc' ? 1 : -1
  return list.sort((a, b) => {
    if (field === 'date') {
      const ta = new Date(a.createdAt).getTime()
      const tb = new Date(b.createdAt).getTime()
      return dir * (ta - tb)
    }
    if (field === 'size') {
      return dir * ((a.size || 0) - (b.size || 0))
    }
    // title
    return dir * (a.title || '').localeCompare(b.title || '', 'zh-CN')
  })
})

// 从路由与列表派生的计算属性
const q = computed(() => (route.query.q as string) || '')
// 字幕组列表：从当前搜索结果中探测（按数量排序），点击后通过 API fansub 参数筛选
const fansubList = computed(() => {
  const map = new Map<string, number>()
  items.value.forEach(it => {
    const name = it.fansub?.name
    if (name) map.set(name, (map.get(name) || 0) + 1)
  })
  return Array.from(map.entries())
    .map(([name, count]) => ({ name, count }))
    .sort((a, b) => b.count - a.count)
})
// 列表直接使用接口返回的 items（字幕组筛选通过 API 的 fansub 参数完成；排序由 sortedItems 处理）
const filteredItems = computed(() => sortedItems.value)
// 是否还有更多结果：以当页返回数是否满页来判断，不信任 API 的 complete 字段
const hasMore = computed(() => items.value.length >= pageSize)
// 用户到达过的最高页码，避免回第一页后丢失后面页码
const maxKnownPage = ref(1)
// 总数：API 仅在 complete 时可知；用于文案展示
const totalCount = computed(() => {
  const base = (page.value - 1) * pageSize + items.value.length
  if (apiComplete.value && !hasMore.value) return base
  if (apiComplete.value && hasMore.value) return base
  return Math.max(base, page.value * pageSize)
})
// 分页组件用 total。保留已知页码、当页满页时乐观假定下一页。
const totalForPagination = computed(() => {
  const floor = maxKnownPage.value * pageSize   // 至少涵盖已访问过的最高页
  if (hasMore.value) {
    return Math.max((page.value + 1) * pageSize, floor)
  }
  const total = (page.value - 1) * pageSize + items.value.length
  return Math.max(total, floor, 1)
})
const tmdbName = computed(() => (route.query.tmdbName as string) || '')
const tmdbYear = computed(() => (route.query.tmdbYear as string) || '')

// 地址栏关键词变化时同步输入框并拉取数据
watch(() => q.value, (v) => {
  inputKeyword.value = v
  maxKnownPage.value = 1
  fetchData()
}, { immediate: false })

watch(() => page.value, () => {
  fetchData()
})

watch(() => route.query.fansub, (value) => {
  selectedFansub.value = typeof value === 'string' ? value : ''
  maxKnownPage.value = 1
  fetchData()
})

// 挂载时从本地恢复自定义标签并拉取搜索数据
onMounted(() => {
  inputKeyword.value = q.value
  selectedFansub.value = typeof route.query.fansub === 'string' ? route.query.fansub : ''
  try {
    const raw = localStorage.getItem(FANSUB_TAGS_KEY)
    if (raw) {
      const arr = JSON.parse(raw)
      if (Array.isArray(arr)) customFansubTags.value = arr.filter((t): t is string => typeof t === 'string')
    }
  } catch (_) {}
  fetchData()
})

// 切换选中字幕组并重新请求
function toggleFansub(name: string) {
  const next = selectedFansub.value === name ? '' : name
  maxKnownPage.value = 1
  void router.push({
    path: route.path,
    query: { ...route.query, fansub: next || undefined, page: undefined },
  })
}

// 添加自定义字幕组标签并持久化
function addCustomTag() {
  const v = customFansubInput.value.trim()
  if (!v) return
  if (customFansubTags.value.includes(v)) {
    customFansubInput.value = ''
    return
  }
  customFansubTags.value = [...customFansubTags.value, v]
  try {
    localStorage.setItem(FANSUB_TAGS_KEY, JSON.stringify(customFansubTags.value))
  } catch (_) {}
  customFansubInput.value = ''
}

// 移除自定义标签，若当前选中则清空筛选并刷新
function removeCustomTag(tag: string) {
  customFansubTags.value = customFansubTags.value.filter(t => t !== tag)
  try {
    localStorage.setItem(FANSUB_TAGS_KEY, JSON.stringify(customFansubTags.value))
  } catch (_) {}
  if (selectedFansub.value === tag) {
    void router.push({
      path: route.path,
      query: { ...route.query, fansub: undefined, page: undefined },
    })
  }
}

// 清空字幕组筛选并刷新
function clearFansub() {
  maxKnownPage.value = 1
  void router.push({
    path: route.path,
    query: { ...route.query, fansub: undefined, page: undefined },
  })
}

// 提交搜索：只更新关键词，保留 tmdbName/tmdbYear 供磁链页重命名使用
function onSearch() {
  const v = inputKeyword.value.trim()
  if (!v) return
  router.push({
    path: '/anime',
    query: {
      q: v,
      page: undefined,
      fansub: undefined,
      ...(tmdbName.value ? { tmdbName: tmdbName.value } : {}),
      ...(tmdbYear.value ? { tmdbYear: tmdbYear.value } : {}),
    },
  })
}

// 请求动漫花园搜索接口
async function fetchData() {
  const query = q.value.trim()
  if (!query) {
    items.value = []
    return
  }
  loading.value = true
  errMsg.value = null
  try {
    const res = await animeGardenSearch({
      q: query,
      page: page.value,
      page_size: pageSize,
      fansub: selectedFansub.value || undefined,
    })
    const data = (res as any)?.data
    if (!data || !Array.isArray(data.resources)) {
      items.value = []
      return
    }
    // 翻到没有结果的页 → 自动回退到上一页
    if (data.resources.length === 0 && page.value > 1) {
      page.value = Math.max(1, page.value - 1)
      return // watch(page) 会重新触发 fetchData
    }
    items.value = data.resources
    // 记录成功到达的页码，避免回第一页后丢失后面的页码
    if (data.resources.length > 0) {
      maxKnownPage.value = Math.max(maxKnownPage.value, page.value)
    }
    apiComplete.value = data.pagination?.complete ?? (data.resources.length < pageSize)
    // 后端返回的搜索词优化标记
    queryModified.value = !!data.query_modified
    queryUsed.value = data.query_used || ''
  } catch (e: any) {
    errMsg.value = e?.message || '搜索失败'
    items.value = []
  } finally {
    loading.value = false
  }
}

// 打开详情弹窗
function onOpenDetails(it: API.AnimeGardenResource) {
  selected.value = it
  open.value = true
}

// 新窗口打开原页
function openLink(href: string) {
  if (href) window.open(href, '_blank')
}

// 跳转磁链任务页并携带 TMDB 信息（体积转成可读字符串传给 magnet 页）
function openMagnetPage(it: API.AnimeGardenResource) {
  if (!it.magnet) return
  router.push({
    path: '/magnet',
    query: {
      magnet: it.magnet,
      name: it.title,
      size: formatSize(it.size),
      tmdbName: tmdbName.value,
      tmdbYear: tmdbYear.value,
      source: 'anime',
    },
  })
}

// 格式化体积显示（上游 size 单位为字节 → MB/GB）
function formatSize(bytes: number) {
  if (!bytes || !Number.isFinite(bytes)) return '—'
  const mb = bytes / 1024 / 1024
  if (mb >= 1024) return `${(mb / 1024).toFixed(2)} GB`
  return `${mb.toFixed(2)} MB`
}

// 格式化 ISO 日期为本地短格式
function formatDate(iso: string) {
  if (!iso) return '—'
  try {
    const d = new Date(iso)
    return d.toLocaleString('zh-CN', { dateStyle: 'short', timeStyle: 'short' })
  } catch {
    return iso
  }
}
</script>

<template>
  <div class="px-2 md:px-0">
    <div class="flex flex-col gap-3 mb-4">
      <h1 class="text-lg font-semibold truncate min-w-0">动漫花园</h1>
      <form class="flex gap-2" @submit.prevent="onSearch">
        <Input
          v-model="inputKeyword"
          class="flex-1 max-w-md max-sm:h-11"
          placeholder="输入关键词搜索（支持中文/繁体）"
          type="search"
        />
        <Button type="submit" class="max-sm:h-11"><Search aria-hidden="true" />搜索</Button>
      </form>
      <div v-if="q" class="flex flex-col gap-2">
        <p v-if="queryModified && queryUsed && queryUsed !== q" class="text-xs text-amber-600 dark:text-amber-400">
          💡 搜索词已自动优化，实际搜索：{{ queryUsed }}
        </p>
        <!-- 排序控件（仅当页排序，API 不支持服务端排序） -->
        <div v-if="items.length > 0" class="flex items-center gap-1.5 text-xs text-muted-foreground">
          <ArrowUpDown class="w-3.5 h-3.5 shrink-0" />
          <span class="mr-0.5">排序</span>
          <Badge
            v-for="opt in SORT_OPTIONS"
            :key="opt.field"
            :variant="sortField === opt.field ? 'default' : 'outline'"
            class="cursor-pointer hover:opacity-80 select-none h-8 px-2.5 text-xs leading-none flex items-center gap-0.5 transition-colors"
            @click="toggleSort(opt.field)"
          >
            {{ opt.label }}
            <span v-if="sortField === opt.field" class="text-[10px] ml-0.5">{{ sortOrder === 'asc' ? '▲' : '▼' }}</span>
          </Badge>
          <button
            v-if="sortField"
            class="inline-flex items-center justify-center rounded-full w-4 h-4 text-[10px] text-muted-foreground/60 hover:text-muted-foreground hover:bg-muted transition-colors cursor-pointer shrink-0"
            title="清除排序"
            @click="sortField = null; sortOrder = 'desc'"
          >
            <X class="w-3 h-3" />
          </button>
          <span
            v-if="sortField"
            class="text-[10px] text-muted-foreground/40 select-none"
            title="API 不支持服务端排序，仅对当前页结果排序"
          >当页</span>
        </div>
        <div class="flex flex-wrap gap-2 items-center">
          <Badge
            v-for="fs in fansubList"
            :key="fs.name"
            :variant="selectedFansub === fs.name ? 'default' : 'outline'"
            class="cursor-pointer hover:opacity-80 select-none h-8 px-2.5 text-xs leading-none flex items-center"
            @click="toggleFansub(fs.name)"
          >
            {{ fs.name }}
            <span class="ml-1 text-[10px] opacity-70">{{ fs.count }}</span>
          </Badge>
          <template v-if="customFansubTags.length > 0">
            <div v-if="fansubList.length > 0" class="w-px h-4 bg-border shrink-0 self-center" />
            <Badge
              v-for="tag in customFansubTags"
              :key="tag"
              :variant="selectedFansub === tag ? 'default' : 'secondary'"
              class="cursor-pointer hover:opacity-80 select-none h-8 px-2.5 text-xs leading-none flex items-center gap-0.5 pr-1"
              @click="toggleFansub(tag)"
            >
              {{ tag }}
              <span
                class="ml-1 opacity-50 hover:opacity-100 hover:bg-destructive/10 rounded-full w-4 h-4 inline-flex items-center justify-center text-xs leading-none cursor-pointer"
                aria-label="移除标签"
                @click.stop="removeCustomTag(tag)"
              >
                <X class="w-3 h-3" />
              </span>
            </Badge>
          </template>
          <div class="flex items-center gap-1 ml-1 shrink-0">
            <Input
              v-model="customFansubInput"
              type="text"
              control-size="sm"
              class="w-24 px-2"
              placeholder="自定义标签"
              @keydown.enter="addCustomTag"
            />
            <Button
              size="icon-sm"
              variant="ghost"
              aria-label="添加自定义标签"
              :disabled="!customFansubInput.trim()"
              @click="addCustomTag"
            >
              <span class="text-lg leading-none mb-0.5">+</span>
            </Button>
          </div>
          <Button
            v-if="selectedFansub"
            type="button"
            size="sm"
            variant="ghost"
            class="text-muted-foreground"
            @click="clearFansub"
          >
            取消筛选
          </Button>
        </div>
      </div>
    </div>
    <AppLoadingOverlay v-if="loading" />
    <ul v-else-if="filteredItems.length > 0" class="space-y-2.5">
      <SearchResultRow v-for="it in filteredItems" :key="it.id" :title="it.title" @open="onOpenDetails(it)">
        <ResourceMeta v-if="it.type" :icon="Tag" label="类型" :value="it.type" />
        <ResourceMeta :icon="HardDrive" label="大小" :value="formatSize(it.size)" />
        <ResourceMeta v-if="it.fansub?.name" :icon="Captions" label="字幕组" :value="it.fansub.name" />
        <ResourceMeta v-if="it.publisher?.name && it.publisher.name !== it.fansub?.name" :icon="User" label="发布者" :value="it.publisher.name" />
        <ResourceMeta v-if="it.createdAt" :icon="Clock" label="发布时间" :value="formatDate(it.createdAt)" />
        <template v-if="it.href || it.magnet" #actions>
          <Button v-if="it.href" size="icon-sm" variant="ghost" aria-label="打开原页" title="打开原页" @click="openLink(it.href)">
            <ExternalLink class="size-4" aria-hidden="true" />
          </Button>
          <Button v-if="it.magnet" size="sm" variant="outline" @click="openMagnetPage(it)">
            <Magnet class="size-4" aria-hidden="true" />
            解析磁力
          </Button>
        </template>
      </SearchResultRow>
    </ul>
    <AppEmpty v-else :title="errMsg ? '搜索失败' : '暂无结果'">
      <Button v-if="errMsg" size="sm" @click="fetchData">刷新</Button>
    </AppEmpty>
    <div v-if="filteredItems.length > 0" class="flex flex-col items-center gap-2 mt-4 mb-4">
      <p class="text-sm text-muted-foreground">
        <template v-if="apiComplete">共 {{ totalCount }} 条</template>
        <template v-else>第 {{ page }} 页，已加载 {{ (page - 1) * pageSize + filteredItems.length }} 条</template>
      </p>
      <AppPagination
        v-model:page="page"
        :items-per-page="pageSize"
        :total="totalForPagination"
      />
    </div>
    <ResourceDetail
      v-model:open="open"
      source="动漫花园"
      :title="selected?.title || '资源详情'"
      :icon="Clapperboard"
      :highlights="[
        { icon: HardDrive, label: '大小', value: selected ? formatSize(selected.size) : undefined },
        { icon: Tag, label: '类型', value: selected?.type },
      ]"
      :fields="[
        { icon: Captions, label: '字幕组', value: selected?.fansub?.name },
        { icon: User, label: '发布者', value: selected?.publisher?.name },
        { icon: Clock, label: '发布时间', value: selected ? formatDate(selected.createdAt) : undefined },
      ]"
    >
      <template v-if="selected?.href || selected?.magnet" #actions>
        <Button v-if="selected?.href" variant="outline" @click="selected && openLink(selected.href)">
          <ExternalLink aria-hidden="true" />打开原页
        </Button>
        <Button v-if="selected?.magnet" @click="selected && openMagnetPage(selected)">
          <Magnet aria-hidden="true" />解析磁力
        </Button>
      </template>
    </ResourceDetail>
  </div>
</template>
