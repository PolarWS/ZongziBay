<script setup lang="ts">
import { assrtSearch } from '@/api/assrt'
import AppLoadingOverlay from '@/components/AppLoadingOverlay.vue'
import SearchResultRow from '@/components/SearchResultRow.vue'
import ResourceMeta from '@/components/ResourceMeta.vue'
import ResourceDetail from '@/components/ResourceDetail.vue'
import AppEmpty from '@/components/AppEmpty.vue'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Captions, Clock, FileText, Globe, Languages, Search } from 'lucide-vue-next'

const route = useRoute()
const router = useRouter()

const loading = ref(false)
const items = ref<API.AssrtSubItem[]>([])
const errMsg = ref<string | null>(null)
const inputKeyword = ref('')
const detailOpen = ref(false)
const selected = ref<API.AssrtSubItem>()

function subtitleTitle(item: API.AssrtSubItem) {
  return item.native_name || item.videoname || `字幕 #${item.id}`
}

function openDetails(item: API.AssrtSubItem) {
  selected.value = item
  detailOpen.value = true
}

const q = computed(() => (route.query.q as string) || '')
const tmdbName = computed(() => (route.query.tmdbName as string) || '')
const tmdbYear = computed(() => (route.query.tmdbYear as string) || '')
const contentType = computed(() => ['tv', 'anime'].includes(String(route.query.type)) ? String(route.query.type) : 'movie')

watch(() => q.value, (v) => {
  inputKeyword.value = v
  fetchData()
}, { immediate: false })

onMounted(() => {
  inputKeyword.value = q.value
  if (q.value.trim()) fetchData()
})

async function fetchData() {
  const query = q.value.trim()
  if (!query) {
    items.value = []
    return
  }
  loading.value = true
  errMsg.value = null
  try {
    const res = await assrtSearch({ q: query, cnt: 15 })
    const data = (res as any)?.data
    items.value = data?.items ?? []
  } catch (e: any) {
    errMsg.value = e?.message || '搜索失败'
    items.value = []
  } finally {
    loading.value = false
  }
}

function onSearch() {
  const v = inputKeyword.value.trim()
  if (!v) return
  router.replace({ path: '/subtitle', query: { q: v, tmdbName: tmdbName.value, tmdbYear: tmdbYear.value, type: contentType.value } })
}

/** 点击字幕结果：跳转到 magnet 页，文件列表由 ASSRT 详情接口提供（不用 qB 解析） */
function goToMagnet(it: API.AssrtSubItem) {
  router.push({
    path: '/magnet',
    query: {
      subtitleId: String(it.id),
      tmdbName: tmdbName.value || (it.native_name ?? ''),
      tmdbYear: tmdbYear.value,
      type: contentType.value,
    },
  })
}
</script>

<template>
  <div class="px-2 md:px-0">
    <div class="flex flex-col gap-3 mb-4">
      <h1 class="text-lg font-semibold truncate min-w-0">ASSRT 字幕站 字幕</h1>
      <form class="flex gap-2" @submit.prevent="onSearch">
        <Input
          v-model="inputKeyword"
          class="flex-1 max-w-md max-sm:h-11"
          placeholder="输入关键词搜索（至少 3 字）"
          type="search"
        />
        <Button type="submit" class="max-sm:h-11"><Search aria-hidden="true" />搜索</Button>
      </form>
      <p class="text-xs text-muted-foreground">
        字幕服务由
        <a
          href="https://assrt.net"
          target="_blank"
          rel="noreferrer"
          class="underline-offset-2 hover:underline"
        >
          assrt.net
        </a>
        提供
      </p>
    </div>
    <AppLoadingOverlay v-if="loading" />
    <ul v-else-if="items.length > 0" class="space-y-2.5">
      <SearchResultRow
        v-for="it in items"
        :key="it.id"
        :title="subtitleTitle(it)"
        @open="openDetails(it)"
      >
        <ResourceMeta v-if="it.subtype" :icon="FileText" label="格式" :value="it.subtype" />
        <ResourceMeta v-if="it.lang?.desc" :icon="Languages" label="语言" :value="it.lang.desc" />
        <ResourceMeta v-if="it.release_site" :icon="Globe" label="来源" :value="it.release_site" />
        <ResourceMeta v-if="it.upload_time" :icon="Clock" label="上传时间" :value="it.upload_time" />
        <template #actions>
          <Button size="sm" variant="outline" @click="openDetails(it)">
            <Captions class="size-4" aria-hidden="true" />
            查看字幕
          </Button>
        </template>
      </SearchResultRow>
    </ul>
    <AppEmpty v-else :title="errMsg ? '搜索失败' : '暂无结果'">
      <Button v-if="errMsg" size="sm" @click="fetchData">刷新</Button>
    </AppEmpty>
    <ResourceDetail
      v-model:open="detailOpen"
      source="ASSRT 字幕站"
      :title="selected ? subtitleTitle(selected) : '字幕详情'"
      :icon="Captions"
      :highlights="[
        { icon: FileText, label: '格式', value: selected?.subtype },
        { icon: Languages, label: '语言', value: selected?.lang?.desc },
      ]"
      :fields="[
        { icon: Globe, label: '来源', value: selected?.release_site },
        { icon: Clock, label: '上传时间', value: selected?.upload_time },
      ]"
    >
      <template v-if="selected" #actions>
        <Button @click="goToMagnet(selected)">
          <Captions aria-hidden="true" />查看字幕文件
        </Button>
      </template>
    </ResourceDetail>
  </div>
</template>
