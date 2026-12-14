<script setup lang="ts">
import { searchTorrentsApiV1PiratebaySearchGet } from '@/api/pirateBay'
import AppLoadingOverlay from '@/components/AppLoadingOverlay.vue'
import SearchResultRow from '@/components/SearchResultRow.vue'
import ResourceMeta from '@/components/ResourceMeta.vue'
import AppEmpty from '@/components/AppEmpty.vue'
import ResourceDetail from '@/components/ResourceDetail.vue'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  ArrowUpCircle,
  ArrowDownCircle,
  HardDrive,
  Files,
  User,
  Clock,
  Tag,
  Film,
  Magnet,
  Search,
  SlidersHorizontal,
  RotateCcw,
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
} from 'lucide-vue-next'

const route = useRoute()
const router = useRouter()

// 响应式状态：加载、列表、详情弹窗与季/集筛选
const loading = ref(false)
const items = ref<API.PirateBayTorrent[]>([])
const open = ref(false)
const selected = ref<API.PirateBayTorrent | null>(null)
const errMsg = ref<string | null>(null)
const season = ref('')
const episode = ref('')
const filtersOpen = ref(false)

// ---- 排序 ----
type SortField = 'date' | 'size' | 'name' | 'seeders'
type SortOrder = 'asc' | 'desc'
const SORT_OPTIONS: { field: SortField; label: string }[] = [
  { field: 'date', label: '时间' },
  { field: 'size', label: '大小' },
  { field: 'seeders', label: '做种' },
  { field: 'name', label: '名称' },
]
const sortField = ref<SortField | null>(null)
const sortOrder = ref<SortOrder>('desc')

function toggleSort(field: SortField) {
  if (sortField.value === field) {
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

const sortedItems = computed(() => {
  const list = [...items.value]
  const field = sortField.value
  if (!field) return list

  const dir = sortOrder.value === 'asc' ? 1 : -1
  return list.sort((a, b) => {
    if (field === 'date') {
      const ta = Number(a.added)
      const tb = Number(b.added)
      return dir * ((isFinite(ta) ? ta : 0) - (isFinite(tb) ? tb : 0))
    }
    if (field === 'size') {
      const sa = Number(a.size)
      const sb = Number(b.size)
      return dir * ((isFinite(sa) ? sa : 0) - (isFinite(sb) ? sb : 0))
    }
    if (field === 'seeders') {
      const sa = Number(a.seeders)
      const sb = Number(b.seeders)
      return dir * ((isFinite(sa) ? sa : 0) - (isFinite(sb) ? sb : 0))
    }
    // name
    return dir * (a.name || '').localeCompare(b.name || '', 'zh-CN')
  })
})

// 从路由派生的计算属性
const q = computed(() => (route.query.q as string) || '')
const tmdbName = computed(() => (route.query.tmdbName as string) || '')
const tmdbYear = computed(() => (route.query.tmdbYear as string) || '')

// 年份筛选（可选），同步到 URL；优先从 tmdbYear 回填
const year = ref('')
watch([() => route.query.year, tmdbYear], ([urlYear, tmdb]) => {
  const fromUrl = String(urlYear ?? '')
  const fromTmdb = String(tmdb ?? '')
  if (fromUrl) year.value = fromUrl
  else if (fromTmdb) year.value = fromTmdb
  else if (!year.value) year.value = ''
}, { immediate: true })

// 从关键词中解析 SxxExx / Sxx / Exx 并回填到季/集输入框
const initFromQ = () => {
  const currentQ = q.value
  let match = currentQ.match(/(.+?)\s+S(\d+)E(\d+)/i)
  if (match) {
    season.value = match[2] ?? ''
    episode.value = match[3] ?? ''
    return
  }
  match = currentQ.match(/(.+?)\s+S(\d+)/i)
  if (match) {
    season.value = match[2] ?? ''
    episode.value = ''
    return
  }
  match = currentQ.match(/(.+?)\s+E(\d+)/i)
  if (match) {
    season.value = ''
    episode.value = match[2] ?? ''
    return
  }
  season.value = ''
  episode.value = ''
}

// 关键词变化时先解析季/集，再拉取列表
watch(() => q.value, initFromQ, { immediate: true })

watch(() => q.value, () => {
  fetchData()
})

// 挂载时拉取海盗湾搜索结果
onMounted(() => {
  fetchData()
})

// 格式化文件大小显示
const formatSize = (s: string) => {
  const n = Number(s)
  if (!isFinite(n) || n <= 0) return '—'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let i = 0
  let v = n
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024
    i++
  }
  return `${v.toFixed(2)} ${units[i]}`
}

// 格式化时间戳为本地日期时间
const formatAdded = (s: string) => {
  const n = Number(s)
  if (!isFinite(n) || n <= 0) return '—'
  const ms = n > 1e12 ? n : n * 1000
  const d = new Date(ms)
  const pad = (x: number) => String(x).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

// 应用季/集与年份筛选：拼成新关键词并写回路由，再请求
const onApplyFilter = () => {
  let base = q.value
  base = base.replace(/\s+S\d+E\d+/i, '')
             .replace(/\s+S\d+/i, '')
             .replace(/\s+E\d+/i, '')
             .trim()
  let suffix = ''
  if (season.value) {
    const s = season.value.toString().padStart(2, '0')
    suffix += ` S${s}`
    if (episode.value) {
      const e = episode.value.toString().padStart(2, '0')
      suffix += `E${e}`
    }
  }
  const newQ = suffix ? `${base}${suffix}` : base
  const newYear = (year.value && String(year.value).trim()) || undefined
  const query = { ...route.query, q: newQ } as Record<string, string>
  if (newYear) query.year = newYear
  else delete query.year
  router.replace({ query }).then(() => {
    fetchData()
  })
}

// 清除季/集和年份后重新应用筛选
const onClearFilter = () => {
  season.value = ''
  episode.value = ''
  year.value = ''
  onApplyFilter()
}

// 请求海盗湾搜索接口（关键词 + 可选年份）
const fetchData = async () => {
  const baseQ = q.value.trim()
  // 仅当用户点击「筛选」写入的 year 才参与搜索，不用 tmdbYear 默认带出
const yearPart = (route.query.year as string)?.trim() || ''
  const query = [baseQ, yearPart].filter(Boolean).join(' ')
  if (!query) {
    items.value = []
    return
  }
  loading.value = true
  try {
    const res = await searchTorrentsApiV1PiratebaySearchGet({ q: query })
    const code = (res as any)?.code ?? 0
    const msg = (res as any)?.message ?? ''
    const data = (res as any)?.data ?? []
    const ok = code === 0 || code === 200
    if (!ok) {
      errMsg.value = msg || '搜索失败'
      items.value = []
    } else {
      errMsg.value = null
      items.value = Array.isArray(data) ? data : []
    }
  } finally {
    loading.value = false
  }
}

// 打开详情弹窗
const onOpenDetails = (it: API.PirateBayTorrent) => {
  selected.value = it
  open.value = true
}

// 跳转磁链任务创建页并携带 TMDB 信息
const openMagnetPage = (it: API.PirateBayTorrent) => {
  if (!it.magnet) return
  router.push({
    path: '/magnet',
    query: {
      magnet: it.magnet,
      name: it.name,
      size: it.size,
      seeders: it.seeders,
      leechers: it.leechers,
      num_files: it.num_files,
      username: it.username,
      added: it.added,
      category: it.category,
      imdb: it.imdb || '',
      tmdbName: tmdbName.value,
      tmdbYear: tmdbYear.value,
    },
  })
}
</script>

<template>
  <div class="mx-auto max-w-5xl space-y-3 sm:space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
      <div class="flex min-w-0 flex-1 items-center gap-2.5 sm:gap-3">
        <span class="grid size-9 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary">
          <Search class="size-4" aria-hidden="true" />
        </span>
        <div class="min-w-0">
          <p v-if="q" class="text-xs text-muted-foreground">海盗湾搜索</p>
          <h1 class="text-lg font-semibold [overflow-wrap:anywhere] sm:text-xl">{{ q || '海盗湾搜索' }}</h1>
        </div>
      </div>
      <Button
        type="button"
        variant="outline"
        class="h-11 sm:hidden"
        aria-controls="torrent-filters"
        :aria-expanded="filtersOpen"
        @click="filtersOpen = !filtersOpen"
      >
        <SlidersHorizontal aria-hidden="true" />筛选
      </Button>
      <form
        id="torrent-filters"
        class="w-full grid-cols-3 gap-2 rounded-lg border border-border bg-card p-3 sm:flex sm:w-auto sm:flex-wrap sm:items-center"
        :class="filtersOpen ? 'grid' : 'hidden'"
        aria-label="搜索筛选"
        @submit.prevent="onApplyFilter(); filtersOpen = false"
      >
        <div class="flex min-w-0 flex-col gap-1 sm:flex-row sm:items-center">
          <label for="torrent-year" class="text-sm font-medium">年份</label>
          <Input
            id="torrent-year"
            v-model="year"
            control-size="sm"
            class="px-2 text-center max-sm:h-11 sm:w-14"
            inputmode="numeric"
            placeholder="可选"
            maxlength="4"
          />
        </div>
        <div class="flex min-w-0 flex-col gap-1 sm:flex-row sm:items-center">
            <label for="torrent-season" class="text-sm font-medium">季</label>
            <Input id="torrent-season" v-model="season" control-size="sm" class="px-1 text-center max-sm:h-11 sm:w-12" inputmode="numeric" placeholder="01" />
        </div>
        <div class="flex min-w-0 flex-col gap-1 sm:flex-row sm:items-center">
            <label for="torrent-episode" class="text-sm font-medium">集</label>
            <Input 
                id="torrent-episode"
                v-model="episode" 
                control-size="sm" class="px-1 text-center max-sm:h-11 sm:w-12"
                inputmode="numeric"
                placeholder="01" 
                :disabled="!season"
            />
        </div>
        <div class="col-span-3 flex justify-end gap-2">
          <Button size="sm" type="submit" class="max-sm:h-11"><SlidersHorizontal aria-hidden="true" />应用</Button>
          <Button size="icon-sm" type="button" variant="outline" class="max-sm:size-11" aria-label="清除筛选" title="清除筛选" @click="onClearFilter">
            <RotateCcw aria-hidden="true" />
          </Button>
        </div>
      </form>
    </div>
    <AppLoadingOverlay v-if="loading" />
    <div v-else-if="items.length > 0">
      <!-- 排序控件（仅当页排序，API 不支持服务端排序） -->
      <div class="mb-2 flex flex-wrap items-center gap-x-1 text-sm text-muted-foreground sm:gap-x-2">
        <ArrowUpDown class="mr-1 size-4 shrink-0" aria-hidden="true" />
        <span class="sr-only">当前页排序</span>
        <Button
          v-for="opt in SORT_OPTIONS"
          :key="opt.field"
          type="button"
          size="sm"
          class="aria-pressed:bg-primary/10 aria-pressed:text-primary max-sm:min-h-11"
          variant="ghost"
          :aria-pressed="sortField === opt.field"
          @click="toggleSort(opt.field)"
        >
          {{ opt.label }}
          <component :is="sortOrder === 'asc' ? ArrowUp : ArrowDown" v-if="sortField === opt.field" class="size-3.5" aria-hidden="true" />
          <span v-if="sortField === opt.field" class="sr-only">{{ sortOrder === 'asc' ? '升序' : '降序' }}</span>
        </Button>
        <span class="ml-auto text-xs tabular-nums">{{ sortedItems.length }} 条</span>
      </div>
      <ul class="divide-y divide-border overflow-hidden rounded-xl border border-border bg-card">
        <SearchResultRow v-for="it in sortedItems" :key="it.id" :title="it.name" compact @open="onOpenDetails(it)">
          <ResourceMeta :icon="HardDrive" label="大小" :value="formatSize(it.size)" />
          <ResourceMeta :icon="ArrowUpCircle" label="做种" :value="it.seeders" />
          <ResourceMeta :icon="ArrowDownCircle" label="下载" :value="it.leechers" />
          <ResourceMeta v-if="it.num_files" class="max-sm:hidden" :icon="Files" label="文件数" :value="it.num_files" />
          <ResourceMeta v-if="it.added" class="max-sm:hidden" :icon="Clock" label="发布时间" :value="formatAdded(it.added)" />
          <ResourceMeta v-if="it.username" class="max-sm:hidden" :icon="User" label="发布用户" :value="it.username" />
          <template v-if="it.magnet" #actions>
            <Button size="sm" variant="outline" aria-label="解析磁力" title="解析磁力" class="max-sm:px-0" @click="openMagnetPage(it)">
              <Magnet class="size-4" aria-hidden="true" />
              <span class="hidden sm:inline">解析磁力</span>
            </Button>
          </template>
        </SearchResultRow>
      </ul>
    </div>
    <AppEmpty v-else :title="errMsg ? '搜索失败' : '暂无结果'">
      <Button v-if="errMsg" size="sm" @click="fetchData">刷新</Button>
    </AppEmpty>
    <ResourceDetail
      v-model:open="open"
      source="海盗湾"
      :title="selected?.name || '资源详情'"
      :icon="Magnet"
      :highlights="[
        { icon: HardDrive, label: '大小', value: formatSize(selected?.size || '') },
        { icon: ArrowUpCircle, label: '做种', value: selected?.seeders },
        { icon: ArrowDownCircle, label: '下载', value: selected?.leechers },
      ]"
      :fields="[
        { icon: Files, label: '文件数', value: selected?.num_files },
        { icon: Clock, label: '发布时间', value: formatAdded(selected?.added || '') },
        { icon: User, label: '发布用户', value: selected?.username },
        { icon: Tag, label: '分类', value: selected?.category },
        { icon: Film, label: 'IMDb', value: selected?.imdb },
      ]"
    >
      <template v-if="selected?.magnet" #actions>
        <Button @click="selected && openMagnetPage(selected)">
          <Magnet aria-hidden="true" />解析磁力
        </Button>
      </template>
    </ResourceDetail>
  </div>
</template>
