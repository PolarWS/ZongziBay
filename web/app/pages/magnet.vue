<script setup lang="ts">
import { parseMagnetApiV1MagnetParsePost } from '@/api/magnet'
import { addTaskApiV1TasksAddPost } from '@/api/tasks'
import { getPathConfigApiV1SystemPathsGet as getSystemPaths, getRenameTemplatesApiV1SystemRenameTemplatesGet } from '@/api/system'
import { assrtDetail, assrtDownloadBatch } from '@/api/assrt'
import AppLoadingOverlay from '@/components/AppLoadingOverlay.vue'
import AppEmpty from '@/components/AppEmpty.vue'
import AppSelect from '@/components/AppSelect.vue'
import FileTypeIcon from '@/components/FileTypeIcon.vue'
import ResourceMeta from '@/components/ResourceMeta.vue'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  ArrowUpCircle,
  ArrowDownCircle,
  HardDrive,
  Files,
  User,
  Clock,
  CalendarDays,
  Tag,
  Film,
  Magnet,
  Settings,
  FolderOpen,
  List,
  FolderTree,
  Pencil,
  Copy,
  ChevronDown,
  Captions,
  FolderDown,
  FolderInput,
  WandSparkles,
  Undo2,
  Plus,
  Check,
  X,
  DownloadCloud,
  Tv,
  Clapperboard,
  Folder,
} from 'lucide-vue-next'

import { toast } from 'vue-sonner'
import { performSmartRename, getExt, extractYearFromFiles } from '@/utils/renamer'
import FileTreeView from '@/components/FileTreeView.vue'

const route = useRoute()
const router = useRouter()

// 响应式状态：任务类型、路径、视图与文件列表
const selectedType = ref('movie')
const taskTypes = [
  { value: 'movie', label: '电影', icon: Film },
  { value: 'tv', label: '剧集', icon: Tv },
  { value: 'anime', label: '番剧', icon: Clapperboard },
  { value: 'default', label: '默认', icon: Folder },
]
const editableYear = ref('')
const customSourcePath = ref('')
const customTargetPath = ref('')
const viewMode = ref<'list' | 'tree'>('list')
const loading = ref(false)
const errMsg = ref<string | null>(null)
/** 文件行：magnet 解析或 ASSRT 详情；字幕模式下 fileIndex 为 null 表示整包，数字表示 filelist 下标 */
const files = ref<(API.MagnetFile & { newName: string; checked: boolean; fileIndex?: number | null })[]>([])
const systemPaths = ref<any>({})
const renameTemplates = ref<{ movie?: string; tv?: string; anime?: string }>({})
const renameTemplateDialogOpen = ref(false)
const editRenameMovie = ref('')
const editRenameTv = ref('')
const editRenameAnime = ref('')
/** 自定义替换内容（name/year 留空则用页面识别；其余留空则按文件名自动识别） */
const customRenameName = ref('')
const customRenameYear = ref('')
const customRenameSeason = ref('')
const customRenameEpisode = ref('')
const customRenameExtra = ref('')
const customRenameSubSuffix = ref('')
const customRenameExt = ref('')
const editRenameName = ref('')
const editRenameYear = ref('')
const editRenameSeason = ref('')
const editRenameEpisode = ref('')
const editRenameExtra = ref('')
const editRenameSubSuffix = ref('')
const editRenameExt = ref('')
const history = ref<string[]>([])
const customKeywords = ref<string[]>([])
const newKeyword = ref('')
const editingFileIndex = ref<number | null>(null)
let filenameBeforeEdit = ''
const selectedFileCount = computed(() => files.value.filter(file => file.checked).length)
const hasSubtitlePackage = computed(() => isSubtitleMode.value && files.value.some(file => file.fileIndex === null))

watch(() => route.fullPath, () => { editingFileIndex.value = null })

async function editFilename(index: number) {
  filenameBeforeEdit = files.value[index]?.newName ?? ''
  editingFileIndex.value = index
  await nextTick()
  document.getElementById(`file-name-${index}`)?.focus()
}

async function finishFilenameEdit(index: number, cancel = false) {
  const file = files.value[index]
  if (cancel && file) file.newName = filenameBeforeEdit
  editingFileIndex.value = null
  await nextTick()
  document.getElementById(`edit-file-name-${index}`)?.focus()
}

async function copyMagnetLink() {
  try {
    await navigator.clipboard.writeText(magnet.value)
    toast.success('已复制磁力链接')
  } catch {
    toast.error('复制失败，请展开链接后手动复制')
  }
}

// 默认勾选的视频扩展名，字幕按单独逻辑处理
const defaultCheckedExts = [
  '.mp4',
  '.mkv',
  '.webm',
  '.mov',
  '.flv',
  '.m4v',
  '.avi',
]

// 常见关键词（用于批量勾选/取消）
const commonKeywords = [
  'Chinese', '中文', 'CHS', 'CHT', 'English', 'Korean', 'Japanese',
  '1080p', '2160p', '4K', 'HDR', 'HEVC', 'x265', 'x264'
]

// 从路由与类型派生的计算属性
const magnet = computed(() => (route.query.magnet as string) || '')
const subtitleId = computed(() => {
  const v = route.query.subtitleId as string
  if (!v) return null
  const n = parseInt(v, 10)
  return Number.isFinite(n) ? n : null
})
const isSubtitleMode = computed(() => subtitleId.value != null && !magnet.value.trim())
const tmdbName = computed(() => (route.query.tmdbName as string) || '')
const tmdbYear = computed(() => (route.query.tmdbYear as string) || '')
const routeType = computed(() => route.query.type as string)
const category = computed(() => (route.query.category as string) || '')
const source = computed(() => (route.query.source as string) || '')
const defaultType = computed(() => {
  if (['movie', 'tv', 'anime', 'default'].includes(routeType.value)) return routeType.value
  if (source.value === 'anime') return 'anime'
  if (['205', '208'].includes(category.value)) return 'tv'
  return 'movie'
})
const subtitleDetail = ref<API.AssrtSubDetail | null>(null)
const info = computed(() => {
  if (isSubtitleMode.value && subtitleDetail.value) {
    return {
      name: subtitleDetail.value.native_name || subtitleDetail.value.title || `字幕 #${subtitleId.value}`,
      size: subtitleDetail.value.size ? String(subtitleDetail.value.size) : '',
      seeders: '',
      leechers: '',
      num_files: (subtitleDetail.value.filelist?.length ?? 0) ? String((subtitleDetail.value.filelist?.length ?? 0) + (subtitleDetail.value.url ? 1 : 0)) : '',
      username: '',
      added: subtitleDetail.value.upload_time || '',
      category: '',
      imdb: '',
    }
  }
  return {
    name: (route.query.name as string) || '',
    size: (route.query.size as string) || '',
    seeders: (route.query.seeders as string) || '',
    leechers: (route.query.leechers as string) || '',
    num_files: (route.query.num_files as string) || '',
    username: (route.query.username as string) || '',
    added: (route.query.added as string) || '',
    category: category.value,
    imdb: (route.query.imdb as string) || '',
  }
})
const currentPaths = computed(() => {
  const type = selectedType.value
  if (type === 'tv') {
    return {
      download: systemPaths.value.tv_download_path || systemPaths.value.default_download_path,
      target: systemPaths.value.tv_target_path || systemPaths.value.default_target_path
    }
  } else if (type === 'anime') {
    return {
      download: systemPaths.value.anime_download_path || systemPaths.value.default_download_path,
      target: systemPaths.value.anime_target_path || systemPaths.value.default_target_path
    }
  } else if (type === 'movie') {
    return {
      download: systemPaths.value.movie_download_path || systemPaths.value.default_download_path,
      target: systemPaths.value.movie_target_path || systemPaths.value.default_target_path
    }
  }
  return {
    download: systemPaths.value.default_download_path,
    target: systemPaths.value.default_target_path
  }
})
const canUndo = computed(() => history.value.length > 0)
const extensions = computed(() => {
  const extMap = new Map<string, { count: number; checked: number }>()
  files.value.forEach(f => {
    const ext = getExt(f.name || f.path || '')
    if (!ext) return
    const existing = extMap.get(ext) || { count: 0, checked: 0 }
    existing.count++
    if (f.checked) existing.checked++
    extMap.set(ext, existing)
  })
  return Array.from(extMap.entries()).map(([ext, stats]) => ({
    ext,
    ...stats,
    allChecked: stats.checked === stats.count,
    someChecked: stats.checked > 0 && stats.checked < stats.count
  })).sort((a, b) => b.count - a.count)
})
const detectedKeywords = computed(() => {
  const allKeywords = [...new Set([...commonKeywords, ...customKeywords.value])]
  const result = allKeywords.map(k => ({
    keyword: k,
    isCustom: customKeywords.value.includes(k),
    count: 0,
    checked: 0
  }))
  files.value.forEach(f => {
    const name = f.name || f.path || ''
    result.forEach(item => {
      if (name.toLowerCase().includes(item.keyword.toLowerCase())) {
        item.count++
        if (f.checked) item.checked++
      }
    })
  })
  return result.filter(item => item.count > 0 || item.isCustom).map(item => ({
    ...item,
    allChecked: item.checked === item.count && item.count > 0,
    someChecked: item.checked > 0 && item.checked < item.count
  }))
})

// 根据来源与分类同步任务类型
watch(defaultType, (v) => {
  selectedType.value = v
}, { immediate: true })

// 初始化年份：优先用 TMDB 传来的年份
watch(tmdbYear, (v) => {
  if (v) editableYear.value = v
}, { immediate: true })

let fileListRequest = 0

function loadFileList() {
  const requestId = ++fileListRequest
  files.value = []
  errMsg.value = null
  history.value = []
  subtitleDetail.value = null
  if (isSubtitleMode.value) fetchSubtitleFiles(requestId)
  else if (magnet.value.trim()) fetchFiles(requestId)
  else loading.value = false
}

// 路由 query 变化时重新拉取（例如从字幕页跳转到本页会复用组件）
watch([subtitleId, magnet], () => {
  loadFileList()
}, { immediate: false })

onMounted(() => {
  fetchPaths()
  loadFileList()
})

// 格式化文件大小显示
const formatFileSize = (size: number) => {
  if (!Number.isFinite(size) || size <= 0) return '—'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let i = 0
  let v = size
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024
    i++
  }
  return `${v.toFixed(2)} ${units[i]}`
}

const formattedResourceSize = computed(() => {
  const size = info.value.size
  if (!size) return ''
  return Number.isFinite(Number(size)) ? formatFileSize(Number(size)) : size
})

const formattedResourceDate = computed(() => {
  const value = info.value.added
  if (!value || !/^\d+$/.test(value)) return value
  const timestamp = Number(value)
  const date = new Date(timestamp < 1e12 ? timestamp * 1000 : timestamp)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN', { hour12: false })
})

const fileBasename = (path: string) => path.split(/[\\/]/).pop() || path

// 解析磁链获取文件列表并初始化勾选与重命名
const fetchFiles = async (requestId: number) => {
  const link = magnet.value.trim()
  loading.value = true
  try {
    const res = await parseMagnetApiV1MagnetParsePost({ magnet_link: link })
    if (requestId !== fileListRequest) return
    const code = (res as any)?.code ?? 0
    const msg = (res as any)?.message ?? ''
    const data = (res as any)?.data ?? null
    const ok = code === 0 || code === 200
    if (!ok) {
      errMsg.value = msg || '解析失败'
      files.value = []
    } else {
      errMsg.value = null
      const list = Array.isArray((data as any)?.files) ? (data as any).files : []
      files.value = list.map((it: API.MagnetFile) => {
        const ext = getExt(it.name || it.path || '')
        const name = it.name || it.path || ''
        let checked = defaultCheckedExts.includes(ext)
        // 字幕一律默认勾选：字幕体积很小，且随种子附带的字幕天然与片源版本匹配。
        // 旧逻辑只勾选文件名含 Chinese/中文/CHS/CHT 的字幕，会把 YIFY 这类
        // 不带语言标记的 .srt 默认排除（priority=0 → 根本不下载），
        // 结果就是片子下完了却没有任何字幕。
        const subExts = ['.srt', '.ass', '.ssa', '.vtt', '.sub', '.idx']
        if (subExts.includes(ext)) {
          checked = true
        }
        return {
          ...it,
          newName: tmdbName.value ? `${tmdbName.value}/${it.name}` : it.name,
          checked,
        }
      })
      if (!editableYear.value && files.value.length > 0) {
        editableYear.value = extractYearFromFiles(files.value)
      }
    }
  } catch (error) {
    if (requestId === fileListRequest) {
      errMsg.value = (error instanceof Error && error.message) || '解析磁力链接失败'
    }
  } finally {
    if (requestId === fileListRequest) loading.value = false
  }
}

// 字幕模式：用 ASSRT 详情接口拉取文件列表（整包 + filelist），不用 qB 解析
const fetchSubtitleFiles = async (requestId: number) => {
  const id = subtitleId.value
  if (id == null) return
  loading.value = true
  try {
    const res = await assrtDetail({ id })
    if (requestId !== fileListRequest) return
    const data = (res as any)?.data ?? null
    if (!data) {
      errMsg.value = (res as any)?.message || '获取字幕详情失败'
      files.value = []
      return
    }
    subtitleDetail.value = data as API.AssrtSubDetail
    const list: (API.MagnetFile & { newName: string; checked: boolean; fileIndex?: number | null })[] = []
    const baseName = tmdbName.value || data.native_name || data.title || `字幕${id}`
    if (data.url) {
      list.push({
        name: data.filename || '整包',
        path: '__package__',
        size: data.size ?? 0,
        newName: baseName ? `${baseName}/${(data.filename || 'package')}` : (data.filename || 'package'),
        checked: false,
        fileIndex: null,
      })
    }
    const subExts = ['.srt', '.ass', '.ssa', '.vtt', '.sub', '.idx']
    ;(data.filelist || []).forEach((f: API.AssrtFileListItem, i: number) => {
      const name = f.f || f.url || ''
      const ext = getExt(name)
      const isSub = subExts.includes(ext)
      list.push({
        name,
        path: f.url || '',
        size: parseInt(String(f.s || 0), 10) || 0,
        newName: baseName ? `${baseName}/${name}` : name,
        checked: isSub,
        fileIndex: i,
      })
    })
    files.value = list
  } catch (error) {
    if (requestId === fileListRequest) {
      errMsg.value = (error instanceof Error && error.message) || '获取字幕详情失败'
    }
  } finally {
    if (requestId === fileListRequest) loading.value = false
  }
}

// 获取系统路径配置与智能重命名模板
const fetchPaths = async () => {
  try {
    const [pathsRes, templatesRes] = await Promise.all([
      getSystemPaths(),
      getRenameTemplatesApiV1SystemRenameTemplatesGet(),
    ])
    if (pathsRes && pathsRes.code === 200) {
      systemPaths.value = pathsRes.data || {}
    }
    if (templatesRes && templatesRes.code === 200 && templatesRes.data) {
      renameTemplates.value = templatesRes.data
    }
  } catch (e) {
    console.error(e)
  }
}

// 保存当前文件列表到撤销历史
const saveHistory = () => {
  history.value.push(JSON.stringify(files.value))
}

// 撤销：恢复到上一次重命名前的状态
const undo = () => {
  const last = history.value.pop()
  if (last) {
    const restored = JSON.parse(last)
    if (Array.isArray(restored) && restored.length === files.value.length) {
      files.value.forEach((f, i) => {
        f.newName = restored[i].newName
      })
    } else {
      files.value = restored
    }
  }
}

// 按扩展名批量勾选/取消
const toggleExtension = (ext: string) => {
  const target = extensions.value.find(e => e.ext === ext)
  if (!target) return
  const newValue = !target.allChecked
  files.value.forEach(f => {
    if (getExt(f.name || f.path || '') === ext) {
      f.checked = newValue
    }
  })
}

// 添加自定义关键词
const addCustomKeyword = () => {
  const val = newKeyword.value.trim()
  if (!val) return
  if (!commonKeywords.includes(val) && !customKeywords.value.includes(val)) {
    customKeywords.value.push(val)
  }
  newKeyword.value = ''
}

const removeCustomKeyword = (keyword: string) => {
  customKeywords.value = customKeywords.value.filter(k => k !== keyword)
}

// 按关键词批量勾选/取消
const toggleKeyword = (keyword: string) => {
  const target = detectedKeywords.value.find(k => k.keyword === keyword)
  if (!target) return
  const newValue = !target.allChecked
  files.value.forEach(f => {
    const name = f.name || f.path || ''
    if (name.toLowerCase().includes(keyword.toLowerCase())) {
      f.checked = newValue
    }
  })
}

// 智能重命名并保存历史（使用 config 中的模板与自定义内容）
const smartRename = () => {
  const selectedFiles = files.value.filter(f => f.checked)
  if (selectedFiles.length === 0) {
    toast.warning('请先勾选需要重命名的文件')
    return
  }

  saveHistory()
  const name = (customRenameName.value?.trim() || tmdbName.value || info.value.name || '').trim()
  const year = (customRenameYear.value?.trim() || editableYear.value || '').trim()
  performSmartRename(
    files.value,
    selectedType.value as 'movie' | 'tv' | 'anime' | 'default',
    name,
    year || undefined,
    renameTemplates.value,
    {
      season: customRenameSeason.value,
      episode: customRenameEpisode.value,
      extra: customRenameExtra.value,
      sub_suffix: customRenameSubSuffix.value,
      ext: customRenameExt.value,
    },
  )
  toast.success(`已为 ${selectedFiles.length} 个文件生成新名称`)
}

// 打开智能重命名模板弹窗：模板用 config/会话缓存，内容用当前页面识别结果预填（可修改）
const openRenameTemplateDialog = () => {
  editRenameMovie.value = renameTemplates.value.movie ?? ''
  editRenameTv.value = renameTemplates.value.tv ?? ''
  editRenameAnime.value = renameTemplates.value.anime ?? ''
  // 资源名、年份：优先用当前页面已识别/输入的值，便于用户看到并修改
  editRenameName.value = (customRenameName.value || tmdbName.value || info.value?.name || '').trim()
  editRenameYear.value = (customRenameYear.value || editableYear.value || '').trim()
  editRenameSeason.value = customRenameSeason.value
  editRenameEpisode.value = customRenameEpisode.value
  editRenameExtra.value = customRenameExtra.value
  editRenameSubSuffix.value = customRenameSubSuffix.value
  editRenameExt.value = customRenameExt.value
  renameTemplateDialogOpen.value = true
}

// 确认并应用自定义模板与内容（仅当次会话生效）
const confirmRenameTemplateDialog = () => {
  renameTemplates.value = {
    movie: editRenameMovie.value.trim() || undefined,
    tv: editRenameTv.value.trim() || undefined,
    anime: editRenameAnime.value.trim() || undefined,
  }
  customRenameName.value = editRenameName.value.trim() || ''
  customRenameYear.value = editRenameYear.value.trim() || ''
  customRenameSeason.value = editRenameSeason.value.trim() || ''
  customRenameEpisode.value = editRenameEpisode.value.trim() || ''
  customRenameExtra.value = editRenameExtra.value
  customRenameSubSuffix.value = editRenameSubSuffix.value
  customRenameExt.value = editRenameExt.value.trim() || ''
  renameTemplateDialogOpen.value = false
}

// 确认添加任务并跳转首页（字幕模式走 assrtDownload，否则走 qB 任务接口）
const onConfirm = async () => {
  if (loading.value) return
  const id = subtitleId.value
  const link = magnet.value.trim()
  if (isSubtitleMode.value) {
    if (id == null) return
    const selectedFiles = files.value.filter(f => f.checked)
    if (selectedFiles.length === 0) {
      errMsg.value = '请至少勾选一个文件'
      return
    }
    errMsg.value = null
    const targetPath = (customTargetPath.value || currentPaths.value.target || '').trim()
    const downloadPath = (customSourcePath.value || currentPaths.value.download || '').trim()
    if (!targetPath) {
      errMsg.value = '请选择或填写归档路径（任务设置中的目标路径）'
      return
    }
    loading.value = true
    try {
      const res = await assrtDownloadBatch({
        id,
        target_path: targetPath,
        download_path: downloadPath || undefined,
        items: selectedFiles.map(f => ({
          file_index: f.fileIndex ?? undefined,
          file_rename: f.newName || f.name || undefined,
        })),
      })
      const msg = (res as any)?.data?.message
      if (msg) toast.success(msg)
      router.push('/')
    } catch (e: any) {
      errMsg.value = e?.message || '添加字幕任务失败'
    } finally {
      loading.value = false
    }
    return
  }
  if (!link) return
  loading.value = true
  errMsg.value = null
  try {
    const selectedFiles = files.value.filter(f => f.checked)
    const fileTasks = selectedFiles.map(f => {
      const newName = f.newName || f.name || ''
      const idx1 = newName.lastIndexOf('/')
      const idx2 = newName.lastIndexOf('\\')
      const idx = Math.max(idx1, idx2)
      const targetPath = idx >= 0 ? newName.slice(0, idx) : ''
      const fileRename = idx >= 0 ? newName.slice(idx + 1) : newName
      return {
        sourcePath: f.path || f.name || '',
        targetPath,
        file_rename: fileRename
      }
    })
    const req: API.AddTaskRequest = {
      taskName: info.value.name || '未命名任务',
      sourceUrl: link,
      file_tasks: fileTasks,
      type: selectedType.value,
      sourcePath: customSourcePath.value || undefined,
      targetPath: customTargetPath.value || undefined
    }
    const res = await addTaskApiV1TasksAddPost(req)
    if (res && (res.code === 0 || res.code === 200)) {
      router.push('/')
    } else {
      errMsg.value = res?.message || '添加任务失败'
    }
  } catch (e: any) {
    errMsg.value = e.message || '添加任务发生错误'
  } finally {
    loading.value = false
  }
}

const onCancel = () => {
  router.back()
}
</script>

<template>
  <div class="mx-auto max-w-6xl" :class="{ 'max-sm:pb-[calc(5rem+env(safe-area-inset-bottom))]': files.length > 0 }">
    <div class="grid grid-cols-1 gap-4">
      <section class="min-w-0 space-y-4 rounded-xl border border-border bg-card p-4 sm:p-6" aria-labelledby="resource-title">
        <div class="flex items-start gap-3">
          <span class="grid size-10 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary">
            <component :is="isSubtitleMode ? Captions : Magnet" class="size-5" aria-hidden="true" />
          </span>
          <div class="min-w-0 flex-1">
            <p class="mb-1 text-sm font-medium text-muted-foreground">{{ isSubtitleMode ? 'ASSRT 字幕 #' + subtitleId : '磁链解析' }}</p>
            <h1 id="resource-title" class="text-xl font-bold leading-snug [overflow-wrap:anywhere] sm:text-3xl">{{ info.name || '未命名资源' }}</h1>
          </div>
          <Button v-if="magnet" size="icon-sm" variant="outline" class="max-sm:size-11" aria-label="复制磁力链接" title="复制磁力链接" @click="copyMagnetLink">
            <Copy aria-hidden="true" />
          </Button>
        </div>
        <div v-if="formattedResourceSize || info.num_files || info.seeders || info.leechers || formattedResourceDate || info.username || info.category || info.imdb" class="flex flex-wrap items-center gap-x-5 gap-y-2 rounded-lg bg-muted/50 px-3 py-2.5 text-sm text-muted-foreground">
          <ResourceMeta v-if="formattedResourceSize" :icon="HardDrive" label="大小" :value="formattedResourceSize" />
          <ResourceMeta v-if="info.num_files" :icon="Files" label="文件数" :value="info.num_files + ' 个文件'" />
          <ResourceMeta v-if="info.seeders" :icon="ArrowUpCircle" label="做种" :value="info.seeders" />
          <ResourceMeta v-if="info.leechers" :icon="ArrowDownCircle" label="下载" :value="info.leechers" />
          <ResourceMeta v-if="formattedResourceDate" :icon="Clock" label="发布时间" :value="formattedResourceDate" />
          <ResourceMeta v-if="info.username" :icon="User" label="发布用户" :value="info.username" />
          <ResourceMeta v-if="info.category" :icon="Tag" label="分类" :value="info.category" />
          <ResourceMeta v-if="info.imdb" :icon="Film" label="IMDb" :value="info.imdb" />
        </div>
        <details v-if="magnet" class="group">
          <summary class="flex min-h-11 w-fit cursor-pointer list-none items-center gap-2 rounded-md px-2 text-sm text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring sm:min-h-8 [&::-webkit-details-marker]:hidden">
            <ChevronDown class="size-4 transition-transform group-open:rotate-180" aria-hidden="true" />
            磁力链接
          </summary>
          <p class="mt-2 break-all rounded-lg border border-border bg-background p-3 font-mono text-xs text-muted-foreground">{{ magnet }}</p>
        </details>
      </section>
      <section class="min-w-0 space-y-4 rounded-xl border border-border bg-card p-3 sm:p-6" aria-labelledby="task-files-title">
        <div class="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 sm:grid-cols-[minmax(0,1fr)_auto_auto]">
          <div class="flex min-w-0 items-center gap-2 sm:gap-3">
             <div class="p-2 bg-primary/10 rounded-lg shrink-0">
               <FolderOpen class="w-5 h-5 text-primary" />
             </div>
             <h2 id="task-files-title" class="whitespace-nowrap text-base font-semibold text-foreground sm:text-lg">
               文件列表
             </h2>
          </div>
          <Button type="button" class="max-sm:h-11" @click="smartRename">
            <WandSparkles aria-hidden="true" />
            智能重命名
          </Button>
          <div class="col-span-full flex flex-wrap items-center gap-2 border-t border-border pt-3 sm:col-auto sm:border-0 sm:pt-0" role="group" aria-label="文件操作">
            <div class="flex items-center gap-1" role="group" aria-label="文件视图">
               <Button
                 size="icon"
                 variant="outline"
                 class="aria-pressed:border-primary aria-pressed:bg-primary/10 aria-pressed:text-primary max-sm:size-11"
                 @click="viewMode = 'list'"
                 title="列表视图"
                 aria-label="列表视图"
                 :aria-pressed="viewMode === 'list'"
               >
                 <List aria-hidden="true" />
               </Button>
               <Button
                 size="icon"
                 variant="outline"
                 class="aria-pressed:border-primary aria-pressed:bg-primary/10 aria-pressed:text-primary max-sm:size-11"
                 @click="viewMode = 'tree'"
                 title="树形视图"
                 aria-label="树形视图"
                 :aria-pressed="viewMode === 'tree'"
               >
                 <FolderTree aria-hidden="true" />
               </Button>
            </div>

            <Button
              size="icon"
              variant="outline"
              class="max-sm:size-11"
              title="自定义重命名模板"
              aria-label="自定义重命名模板"
              @click="openRenameTemplateDialog"
            >
              <Pencil aria-hidden="true" />
            </Button>
            <Button
              v-if="canUndo"
              variant="secondary"
              class="max-sm:h-11"
              @click="undo"
            >
              <Undo2 aria-hidden="true" />
              撤销
            </Button>
          </div>
        </div>
        <p v-if="hasSubtitlePackage" class="text-sm text-muted-foreground">
          选择整包后会自动解压，仅导入字幕文件，并按包内季目录或文件名分季归档。
        </p>

        <details v-if="files.length > 0" class="group rounded-lg border border-border">
          <summary class="flex min-h-11 cursor-pointer list-none items-center gap-2 px-3 text-sm font-medium focus-visible:outline-2 focus-visible:outline-ring [&::-webkit-details-marker]:hidden">
            <Tag class="size-4 text-primary" aria-hidden="true" />
            按格式和标签选择
            <ChevronDown class="ms-auto size-4 text-muted-foreground group-open:rotate-180" aria-hidden="true" />
          </summary>
          <div class="flex flex-wrap items-center gap-2 border-t border-border p-3" role="group" aria-label="文件筛选">
          <Button
            v-for="item in extensions"
            :key="item.ext"
            type="button"
            variant="outline"
            :aria-pressed="item.allChecked"
            class="gap-1.5 px-2.5 aria-pressed:border-primary aria-pressed:bg-primary/10 aria-pressed:text-primary max-sm:h-11"
            @click="toggleExtension(item.ext)"
          >
            {{ item.ext }}
            <span class="text-xs tabular-nums">{{ item.checked }}/{{ item.count }}</span>
          </Button>
          <div v-for="item in detectedKeywords" :key="item.keyword" class="flex min-w-0 max-w-full items-center gap-1">
            <Button
              type="button"
              :variant="item.someChecked && !item.allChecked ? 'secondary' : 'outline'"
              :aria-pressed="item.allChecked ? true : item.someChecked ? 'mixed' : false"
              class="min-w-0 shrink gap-1.5 border border-input px-2.5 aria-pressed:border-primary aria-pressed:bg-primary/10 aria-pressed:text-primary max-sm:h-11"
              @click="toggleKeyword(item.keyword)"
            >
              <span class="truncate" :title="item.keyword">{{ item.keyword }}</span>
              <span class="shrink-0 text-xs tabular-nums">{{ item.checked }}/{{ item.count }}</span>
            </Button>
            <Button
              v-if="item.isCustom"
              type="button"
              size="icon"
              variant="ghost"
              :aria-label="`移除标签 ${item.keyword}`"
              class="text-muted-foreground max-sm:size-11"
              @click="removeCustomKeyword(item.keyword)"
            >
              <X aria-hidden="true" />
            </Button>
          </div>

          <div class="flex items-center gap-1">
             <Input
               v-model="newKeyword"
               type="text"
               class="w-28 px-2 max-sm:h-11"
               aria-label="自定义标签"
               placeholder="自定义标签"
               @keydown.enter="addCustomKeyword"
             />
             <Button
               type="button"
               size="icon"
               variant="outline"
               class="max-sm:size-11"
               aria-label="添加自定义标签"
               @click="addCustomKeyword"
               :disabled="!newKeyword.trim()"
             >
               <Plus aria-hidden="true" />
             </Button>
          </div>
          </div>
        </details>

        <div class="mb-4">
          <AppLoadingOverlay v-if="loading" />
          <template v-else-if="files.length > 0">
            <div v-if="viewMode === 'list'" class="rounded-lg border border-border sm:max-h-[420px] sm:overflow-auto">
              <ul class="divide-y divide-border">
                <li
                  v-for="(file, index) in files"
                  :key="file.path"
                  class="flex min-h-14 items-center gap-1 px-1.5 py-1 hover:bg-muted/35 sm:gap-3 sm:px-3 sm:py-2.5"
                  :class="{ 'bg-primary/5': file.checked }"
                >
                  <div class="grid size-11 shrink-0 place-items-center sm:size-auto">
                    <Checkbox
                      v-model="file.checked"
                      class="relative max-sm:after:absolute max-sm:after:-inset-3.5"
                      :aria-label="`选择 ${fileBasename(file.name || file.path)}`"
                    />
                  </div>
                  <FileTypeIcon :filename="file.name || file.path || ''" />
                  <div class="min-w-0 flex-1">
                    <Input
                      v-if="editingFileIndex === index"
                      :id="`file-name-${index}`"
                      v-model="file.newName"
                      class="max-sm:h-11"
                      aria-label="编辑归档文件名或路径"
                      @keydown.enter.prevent="finishFilenameEdit(index)"
                      @keydown.esc.prevent="finishFilenameEdit(index, true)"
                    />
                    <p v-else class="line-clamp-2 break-all text-sm font-medium text-balance sm:truncate" :title="file.newName || file.path">
                      {{ fileBasename(file.newName || file.name || file.path) }}
                    </p>
                    <p v-if="editingFileIndex === index && file.path" class="mt-1 break-all text-xs text-muted-foreground">
                      原路径 {{ file.path }}
                    </p>
                    <p v-if="editingFileIndex !== index" class="mt-0.5 text-xs tabular-nums text-muted-foreground sm:hidden">{{ formatFileSize(file.size) }}</p>
                  </div>
                  <span v-if="editingFileIndex !== index" class="hidden shrink-0 text-sm tabular-nums text-muted-foreground sm:inline">{{ formatFileSize(file.size) }}</span>
                  <Button
                    v-if="editingFileIndex === index"
                    size="icon"
                    variant="ghost"
                    class="max-sm:size-11"
                    aria-label="完成编辑"
                    title="完成编辑"
                    @click="finishFilenameEdit(index)"
                  >
                    <Check aria-hidden="true" />
                  </Button>
                  <Button
                    v-else
                    :id="`edit-file-name-${index}`"
                    size="icon"
                    variant="ghost"
                    class="max-sm:size-11"
                    aria-label="编辑文件名"
                    title="编辑文件名"
                    @click="editFilename(index)"
                  >
                    <Pencil aria-hidden="true" />
                  </Button>
                </li>
              </ul>
            </div>
            <FileTreeView v-else :files="files" />
          </template>
          <AppEmpty
            v-else
            :title="errMsg ? '解析失败' : '暂无文件'"
            :description="errMsg || '暂未获取到文件列表'"
          />
        </div>

      </section>
      <section class="min-w-0 rounded-xl border border-border bg-card p-4 sm:p-6" aria-labelledby="task-options-title">
        <header class="mb-4 flex items-center gap-3">
          <span class="grid size-9 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary">
            <Settings class="size-5" aria-hidden="true" />
          </span>
          <h2 id="task-options-title" class="text-lg font-semibold">任务设置</h2>
        </header>

        <div
          class="grid grid-cols-2 gap-3 [&>div]:grid-rows-[1.25rem_2.75rem] [&>div>:first-child]:self-center sm:gap-4"
          :class="selectedType === 'movie'
            ? 'lg:grid-cols-[minmax(0,1fr)_minmax(0,.7fr)_minmax(0,2fr)_minmax(0,2fr)]'
            : 'lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)_minmax(0,2fr)]'"
        >
          <div class="grid min-w-0 gap-2 [&>button]:w-full" :class="{ 'col-span-2 lg:col-span-1': selectedType !== 'movie' }">
            <span class="flex items-center gap-2 text-sm font-medium"><Tag class="size-4 text-muted-foreground" aria-hidden="true" />任务类型</span>
            <AppSelect v-model="selectedType" label="任务类型" :options="taskTypes" />
          </div>
          <div v-if="selectedType === 'movie'" class="grid min-w-0 gap-2">
            <Label for="task-year" class="gap-2"><CalendarDays class="size-4 text-muted-foreground" aria-hidden="true" />年份</Label>
            <Input id="task-year" v-model="editableYear" inputmode="numeric" class="h-11" placeholder="年份" />
          </div>
          <div class="col-span-2 grid min-w-0 gap-2 sm:col-span-1">
            <Label for="task-source-path" class="gap-2"><FolderDown class="size-4 text-muted-foreground" aria-hidden="true" />下载路径</Label>
            <Input id="task-source-path" v-model="customSourcePath" class="h-11" :placeholder="currentPaths.download || '默认路径'" />
          </div>
          <div class="col-span-2 grid min-w-0 gap-2 sm:col-span-1">
            <Label for="task-target-path" class="gap-2"><FolderInput class="size-4 text-muted-foreground" aria-hidden="true" />归档路径</Label>
            <Input id="task-target-path" v-model="customTargetPath" class="h-11" :placeholder="currentPaths.target || '默认路径'" />
          </div>
        </div>
      </section>

      <div v-if="files.length > 0" class="fixed inset-x-0 bottom-0 z-20 flex flex-wrap items-center justify-between gap-2 rounded-t-lg border border-border bg-card p-2 pb-[max(.5rem,env(safe-area-inset-bottom))] sm:sticky sm:p-3 lg:rounded-lg">
        <p v-if="errMsg" class="w-full px-1 text-sm text-destructive" role="alert">{{ errMsg }}</p>
        <span class="ms-1 text-sm tabular-nums text-muted-foreground" aria-live="polite">已选 {{ selectedFileCount }} / {{ files.length }}</span>
        <div class="flex items-center gap-2">
          <Button variant="outline" class="h-11" @click="onCancel">取消</Button>
          <Button class="h-11" :disabled="loading || selectedFileCount === 0" @click="onConfirm">
            <DownloadCloud aria-hidden="true" />
            {{ loading ? '处理中…' : '创建任务' }}
          </Button>
        </div>
      </div>
    </div>
  </div>

  <!-- 智能重命名模板自定义弹窗 -->
  <Dialog v-model:open="renameTemplateDialogOpen">
    <DialogContent class="sm:max-w-3xl max-h-[90vh] overflow-y-auto w-[92vw]">
      <DialogHeader>
        <DialogTitle>自定义重命名模板</DialogTitle>
        <DialogDescription>
          修改后仅当次会话生效，下次进入页面会从 config 重新加载。下方占位符会在重命名时被替换。
        </DialogDescription>
      </DialogHeader>
      <div class="space-y-4 py-2">
        <div class="rounded-md bg-muted/60 p-3 text-xs text-muted-foreground">
          <div class="font-medium text-foreground mb-1.5">占位符说明</div>
          <ul class="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-1 list-none">
            <li><code class="bg-muted px-1 rounded">{name}</code> 资源名（TMDB / 自定义标题，如：末日三问）</li>
            <li><code class="bg-muted px-1 rounded">{year}</code> 年份（电影常用，如：2026）</li>
            <li><code class="bg-muted px-1 rounded">{season}</code> 季数（如：1）</li>
            <li><code class="bg-muted px-1 rounded">{ss}</code> 季数补零两位（如：01）</li>
            <li><code class="bg-muted px-1 rounded">{episode}</code> 集数（如：3）</li>
            <li><code class="bg-muted px-1 rounded">{ee}</code> 集数补零两位（如：03）</li>
            <li><code class="bg-muted px-1 rounded">{extra}</code> 额外标记，从原文件名识别 PV/Menu 等；没有则为空</li>
            <li><code class="bg-muted px-1 rounded">{sub_suffix}</code> 字幕语言后缀（如： - CHT）；非字幕文件为空</li>
            <li class="sm:col-span-2"><code class="bg-muted px-1 rounded">{ext}</code> 扩展名（含点号，如：.mkv、.srt）</li>
          </ul>
        </div>
        <div class="space-y-2">
          <Label class="text-xs">电影 (movie)</Label>
          <Input
            v-model="editRenameMovie"
            class="font-mono text-xs"
            placeholder="{name} ({year})/{name} ({year}){extra}{sub_suffix}{ext}"
          />
        </div>
        <div class="space-y-2">
          <Label class="text-xs">剧集 (tv)</Label>
          <Input
            v-model="editRenameTv"
            class="font-mono text-xs"
            placeholder="{name}/Season {season}/{name} S{ss}E{ee}{extra}{sub_suffix}{ext}"
          />
        </div>
        <div class="space-y-2">
          <Label class="text-xs">番剧 (anime)</Label>
          <Input
            v-model="editRenameAnime"
            class="font-mono text-xs"
            placeholder="{name}/Season {season}/{name} S{ss}E{ee}{extra}{sub_suffix}{ext}"
          />
        </div>
        <div class="border-t border-border pt-4 space-y-3">
          <div class="font-medium text-sm text-foreground">替换内容（已按当前页面识别预填，可修改）</div>
          <p class="text-xs text-muted-foreground">
            {name}、{year} 已按当前识别预填；其余字段留空则从文件名自动识别，填写后将覆盖全部勾选文件。{ss}/{ee} 由季数/集数自动补零。
          </p>
          <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div class="space-y-1.5 col-span-2">
              <Label class="text-xs">{name} 资源名</Label>
              <Input
                v-model="editRenameName"
                class="text-xs"
                placeholder="如：怪奇物语"
              />
            </div>
            <div class="space-y-1.5">
              <Label class="text-xs">{year} 年份</Label>
              <Input
                v-model="editRenameYear"
                class="text-xs"
                placeholder="如：2016"
              />
            </div>
            <div class="space-y-1.5">
              <Label class="text-xs">{season} 季数 → {ss}</Label>
              <Input
                v-model="editRenameSeason"
                class="text-xs"
                placeholder="留空自动识别"
              />
            </div>
            <div class="space-y-1.5">
              <Label class="text-xs">{episode} 集数 → {ee}</Label>
              <Input
                v-model="editRenameEpisode"
                class="text-xs"
                placeholder="留空自动识别"
              />
            </div>
            <div class="space-y-1.5">
              <Label class="text-xs">{extra} 额外标记</Label>
              <Input
                v-model="editRenameExtra"
                class="text-xs font-mono"
                placeholder=" - PV"
              />
            </div>
            <div class="space-y-1.5">
              <Label class="text-xs">{sub_suffix} 字幕后缀</Label>
              <Input
                v-model="editRenameSubSuffix"
                class="text-xs font-mono"
                placeholder=" - CHT"
              />
            </div>
            <div class="space-y-1.5">
              <Label class="text-xs">{ext} 扩展名</Label>
              <Input
                v-model="editRenameExt"
                class="text-xs font-mono"
                placeholder=".mkv"
              />
            </div>
          </div>
        </div>
      </div>
      <DialogFooter>
        <Button variant="outline" @click="renameTemplateDialogOpen = false">取消</Button>
        <Button @click="confirmRenameTemplateDialog">确定</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
