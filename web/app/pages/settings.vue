<script setup lang="ts">
import { assrtQuota } from '@/api/assrt'
import { animeGardenTeams } from '@/api/animeGarden'
import { checkConnectionApiV1MagnetCheckGet } from '@/api/magnet'
import { searchTorrentsApiV1PiratebaySearchGet } from '@/api/pirateBay'
import { getConfigApiV1SystemConfigGet, saveConfigApiV1SystemConfigPut, applyDefaultTmdbKeyApiV1SystemConfigApplyDefaultTmdbKeyPost, applyDefaultAssrtKeyApiV1SystemConfigApplyDefaultAssrtKeyPost } from '@/api/system'
import { getTrendingMoviesApiV1TmdbTrendingMovieGet } from '@/api/tmdb'
import request from '@/request'
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion'
import { Button } from '@/components/ui/button'
import Input from '@/components/ui/input/Input.vue'
import { Label } from '@/components/ui/label'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'
import Checkbox from '@/components/ui/checkbox/Checkbox.vue'
import SettingsHelp from '@/components/SettingsHelp.vue'
import DownloaderLogo from '@/components/DownloaderLogo.vue'
import { Palette, Info, Shield, Clapperboard, DownloadCloud, Server, HardDrive, Wand2, Link2, CheckCircle, XCircle, Loader, RefreshCw, ArrowUpCircle, Key, Copy, Eye, EyeOff, ChevronDown, Ban, Play, Trash2, Plug, ArrowUpRight, FolderInput, Repeat2, TriangleAlert, Download, Save, Monitor, Search, Film, User, LockKeyhole, Globe, Languages, Clock, Braces, FolderDown, Folder, Tv } from 'lucide-vue-next'
import { getApiTokens, createApiToken, toggleApiToken, deleteApiToken } from '@/api/apiTokens'
import { onClickOutside } from '@vueuse/core'
import pkg from '../../package.json'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { toast } from 'vue-sonner'
import { sha256 } from '@/utils/crypto'
import { applyTemplate, DEFAULT_RENAME_TEMPLATES } from '@/utils/renamer'

// --- 本地偏好 key ---
const THEME_KEY = 'zongzi_theme'
const DEFAULT_SEARCH_SOURCE_KEY = 'zongzi_default_search_source'
const DEFAULT_TYPE_KEY = 'zongzi_default_type'

type Theme = 'light' | 'dark' | 'system'
type SearchSource = 'piratebay' | 'anime' | 'assrt'
type DefaultType = 'movie' | 'tv'
type SettingsTab =
  | 'prefs'
  | 'security'
  | 'tmdb'
  | 'qb'
  | 'services'
  | 'paths'
  | 'rename'
  | 'trackers'
  | 'apitokens'
  | 'about'

const SETTINGS_TABS: { id: SettingsTab; label: string; icon: typeof Palette }[] = [
  { id: 'prefs', label: '偏好', icon: Palette },
  { id: 'security', label: '安全', icon: Shield },
  { id: 'tmdb', label: 'TMDB', icon: Clapperboard },
  { id: 'qb', label: '下载器', icon: DownloadCloud },
  { id: 'services', label: '服务', icon: Server },
  { id: 'paths', label: '路径', icon: HardDrive },
  { id: 'rename', label: '重命名', icon: Wand2 },
  { id: 'trackers', label: 'Tracker', icon: Link2 },
  { id: 'apitokens', label: 'MCP', icon: Key },
  { id: 'about', label: '关于', icon: Info },
]

const CONFIG_TABS = new Set<SettingsTab>([
  'security',
  'tmdb',
  'qb',
  'services',
  'paths',
  'rename',
  'trackers',
])

const route = useRoute()
const router = useRouter()
const activeTab = computed<SettingsTab>({
  get() {
    const section = route.query.section
    return typeof section === 'string' && SETTINGS_TABS.some(tab => tab.id === section)
      ? section as SettingsTab
      : 'prefs'
  },
  set(section) {
    const query = { ...route.query }
    if (section === 'prefs') delete query.section
    else query.section = section
    void router.push({ path: route.path, query })
  },
})
const activeSection = computed(() => SETTINGS_TABS.find(tab => tab.id === activeTab.value))
const activeTabLabel = computed(() => activeSection.value?.label)
const isConfigTab = computed(() => CONFIG_TABS.has(activeTab.value))

// --- 系统配置（可编辑并保存到服务端 config 文件，按字段编辑）---
const originalConfig = ref<Record<string, any>>({})
const loadingConfig = ref(false)
const savingConfig = ref(false)
const testing = reactive({
  tmdb: false,
  piratebay: false,
  animeGarden: false,
  assrt: false,
  qb: false,
  all: false,
})

// 测试结果：null=未测试, true=通过(✓), false=失败(✗)
const testResults = reactive<Record<string, null | boolean>>({
  tmdb: null,
  piratebay: null,
  animeGarden: null,
  assrt: null,
  qb: null,
})

// 默认密钥应用状态
const applyingDefaults = reactive({
  tmdb: false,
  assrt: false,
})
const showDefaultKeyDialog = ref(false)
const defaultKeyTarget = ref<'tmdb' | 'assrt'>('tmdb')
const MASKED = '****'
const PLACEHOLDER_CONFIGURED = '已配置，留空则保持不变'

/** 脱敏字段展示：**** 显示为空，方便直接输入新值 */
function displaySecret(val: unknown): string {
  const s = typeof val === 'string' ? val : ''
  return !s || s === MASKED ? '' : s
}

/** 保存时：输入为空且原先已配置 → 回传 **** 让后端保留原值 */
function saveSecret(val: string, wasConfigured: boolean): string {
  const trimmed = (val || '').trim()
  if (!trimmed && wasConfigured) return MASKED
  return trimmed
}

const securityPasswordConfigured = ref(false)
const tmdbApiKeyConfigured = ref(false)
const qbPasswordConfigured = ref(false)
const qbApiKeyConfigured = ref(false)
const assrtTokenConfigured = ref(false)

// --- 版本更新检测 ---
const checkingUpdate = ref(false)
const installingUpdate = ref(false)
const latestVersion = ref<string | null>(null)
const serverVersion = ref(pkg.version)
const updateStatus = ref<any>(null)
const updateChecked = ref(false)
let updatePoll: ReturnType<typeof setInterval> | undefined

const hasUpdate = computed(() => {
  if (!latestVersion.value) return false
  return latestVersion.value !== serverVersion.value
})

const loadUpdateStatus = async (showError = true) => {
  checkingUpdate.value = true
  try {
    const response = await request<{ data: Record<string, any> }>('/api/v1/system/updates', { method: 'GET' })
    updateStatus.value = response.data
    serverVersion.value = response.data.current_version || pkg.version
    latestVersion.value = response.data.latest_version
    updateChecked.value = true
  } catch (e: any) {
    if (showError) toast.error(e?.message || '检查更新失败')
  } finally {
    checkingUpdate.value = false
  }
}

const checkUpdate = loadUpdateStatus

const installUpdate = async () => {
  installingUpdate.value = true
  try {
    const response = await request<{ data: Record<string, any> }>('/api/v1/system/updates', { method: 'POST' })
    updateStatus.value = response.data
    updatePoll = setInterval(async () => {
      await loadUpdateStatus(false)
      const phase = updateStatus.value?.phase
      if (phase === 'error' || (phase === 'idle' && updateStatus.value?.current_version === updateStatus.value?.target_version)) {
        if (updatePoll) clearInterval(updatePoll)
        updatePoll = undefined
        installingUpdate.value = false
        if (phase === 'error') toast.error(updateStatus.value.message || '更新失败')
        else {
          serverVersion.value = updateStatus.value.current_version
          toast.success('更新完成，应用已重启')
        }
      }
    }, 2500)
  } catch (e: any) {
    installingUpdate.value = false
    toast.error(e?.message || '启动更新失败')
  }
}

onUnmounted(() => {
  if (updatePoll) clearInterval(updatePoll)
})

const confirmApplyDefaultKeys = async () => {
  const target = defaultKeyTarget.value
  if (target === 'tmdb') applyingDefaults.tmdb = true
  else applyingDefaults.assrt = true
  showDefaultKeyDialog.value = false
  try {
    if (target === 'tmdb') {
      await applyDefaultTmdbKeyApiV1SystemConfigApplyDefaultTmdbKeyPost()
      toast.success('TMDB 默认密钥已应用')
    } else {
      await applyDefaultAssrtKeyApiV1SystemConfigApplyDefaultAssrtKeyPost()
      toast.success('ASSRT 默认密钥已应用')
    }
    await loadConfig()
  } catch (e: any) {
    toast.error(e?.message || '应用默认密钥失败')
  } finally {
    if (target === 'tmdb') applyingDefaults.tmdb = false
    else applyingDefaults.assrt = false
  }
}

const applyDefaultTmdbKey = () => {
  defaultKeyTarget.value = 'tmdb'
  showDefaultKeyDialog.value = true
}

const applyDefaultAssrtKey = () => {
  defaultKeyTarget.value = 'assrt'
  showDefaultKeyDialog.value = true
}

const securityUsername = ref('')
const securityPassword = ref('')
const securitySecretKey = ref('')
const securitySecretKeyConfigured = ref(false)
const securityAlgorithm = ref('')
const securityAccessTokenExpireMinutes = ref<number | null>(null)
const securityRefreshTokenExpireDays = ref<number | null>(null)

function generateSecuritySecretKey() {
  const bytes = crypto.getRandomValues(new Uint8Array(32))
  const key = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('')
  securitySecretKey.value = key
  toast.success('JWT 密钥已随机生成')
}

const tmdbApiKey = ref('')
const tmdbLanguage = ref('')
const tmdbApiDomain = ref('')
const tmdbImageDomain = ref('')
const DEFAULT_TMDB_API_DOMAIN = 'api.themoviedb.org'
const DEFAULT_TMDB_IMAGE_DOMAIN = 'image.tmdb.org'
const tmdbAdvancedSection = ref<string>()
const tmdbConfigChanged = computed(() => {
  const saved = originalConfig.value?.tmdb
  return tmdbApiKey.value.trim() !== displaySecret(saved?.api_key).trim()
    || tmdbLanguage.value !== (saved?.language ?? '')
    || tmdbApiDomain.value !== (saved?.api_domain ?? '')
    || tmdbImageDomain.value !== (saved?.image_domain ?? '')
})

function isCustomTmdbDomain(value: string, defaultDomain: string) {
  const domain = value.trim().toLowerCase().replace(/^https?:\/\//, '').replace(/\/+$/, '')
  return domain !== '' && domain !== defaultDomain
}

watch(() => originalConfig.value?.tmdb, (saved, previous) => {
  if (saved?.api_key !== previous?.api_key
    || saved?.language !== previous?.language
    || saved?.api_domain !== previous?.api_domain
    || saved?.image_domain !== previous?.image_domain) {
    testResults.tmdb = null
  }
})

const qbHost = ref('')
const qbUsername = ref('')
const qbPassword = ref('')
const qbApiKey = ref('')
const qbUseCopy = ref(false)
const qbCopyDeleteOnComplete = ref(false)
const qbSeedingLimitRatio = ref<number | null>(null)
const qbSeedingDeleteOnRatioReached = ref(false)
const qbSeedingDeleteFiles = ref(false)

// 下载器后端选择：qbittorrent / transmission / aria2
type DownloaderType = 'qbittorrent' | 'transmission' | 'aria2'
const downloaderType = ref<DownloaderType>('qbittorrent')
const savedDownloaderType = computed<DownloaderType>(() => originalConfig.value?.downloader?.active || 'qbittorrent')
const tmHost = ref('')
const tmUsername = ref('')
const tmPassword = ref('')
const tmPasswordConfigured = ref(false)
const aria2Host = ref('')
const aria2Secret = ref('')
const aria2SecretConfigured = ref(false)

const piratebayUrl = ref('')
const piratebayParams = ref('')

const animeGardenUrl = ref('')
const animeGardenPageSize = ref<number | null>(null)

const bangumiApiUrl = ref('')

const assrtToken = ref('')
const assrtBaseUrl = ref('')
const isDefaultTmdbKey = ref(false)
const isDefaultAssrtToken = ref(false)

// 当用户手动修改密钥时，自动清除"默认密钥"标记
watch(tmdbApiKey, (val) => {
  if (val.trim()) isDefaultTmdbKey.value = false
})
watch(assrtToken, (val) => {
  if (val.trim()) isDefaultAssrtToken.value = false
})

const pathsDownloadRootPath = ref('')
const pathsTargetRootPath = ref('')
const pathsRootPath = ref('')

const pathsDefaultDownloadPath = ref('')
const pathsMovieDownloadPath = ref('')
const pathsTvDownloadPath = ref('')
const pathsAnimeDownloadPath = ref('')
const pathsTempDownloadPath = ref('')

const pathsDefaultTargetPath = ref('')
const pathsMovieTargetPath = ref('')
const pathsTvTargetPath = ref('')
const pathsAnimeTargetPath = ref('')

const smartRenameMovie = ref('')
const smartRenameTv = ref('')
const smartRenameAnime = ref('')

/** 设置页重命名预览用的示例变量（可改，方便试模板效果） */
const renamePreviewName = ref('末日三问')
const renamePreviewYear = ref('2026')
const renamePreviewSeason = ref('1')
const renamePreviewEpisode = ref('1')
const renamePreviewExtra = ref(' - PV')
const renamePreviewSubSuffix = ref(' - CHT')
const renamePreviewExt = ref('.mkv')

const renamePreviewVars = computed(() => {
  const season = renamePreviewSeason.value.trim() || '1'
  const episode = renamePreviewEpisode.value.trim() || '1'
  const ss = season.padStart(2, '0')
  const ee = episode.padStart(2, '0')
  return {
    name: renamePreviewName.value.trim() || '示例名称',
    year: renamePreviewYear.value.trim() || '2024',
    season,
    ss,
    episode,
    ee,
    extra: renamePreviewExtra.value,
    sub_suffix: renamePreviewSubSuffix.value,
    ext: renamePreviewExt.value || '.mkv',
  }
})

const renamePreviewMovie = computed(() =>
  applyTemplate(smartRenameMovie.value.trim() || DEFAULT_RENAME_TEMPLATES.movie, renamePreviewVars.value),
)
const renamePreviewTv = computed(() =>
  applyTemplate(smartRenameTv.value.trim() || DEFAULT_RENAME_TEMPLATES.tv, renamePreviewVars.value),
)
const renamePreviewAnime = computed(() =>
  applyTemplate(smartRenameAnime.value.trim() || DEFAULT_RENAME_TEMPLATES.anime, renamePreviewVars.value),
)

const trackersText = ref('')
const invalidTrackerLines = computed(() => trackersText.value
  .split('\n')
  .map((tracker, index) => ({ tracker: tracker.trim(), line: index + 1 }))
  .filter(({ tracker }) => tracker && !/^(?:udp|https?):\/\/[^\s]+$/i.test(tracker)))

const invalidRenameTemplates = computed(() => {
  const supported = new Set(['name', 'year', 'season', 'ss', 'episode', 'ee', 'extra', 'sub_suffix', 'ext'])
  const templates: Array<[string, string]> = [
    ['电影', smartRenameMovie.value],
    ['剧集', smartRenameTv.value],
    ['番剧', smartRenameAnime.value],
  ]
  return templates.flatMap(([label, template]) => {
    const unknown = [...template.matchAll(/\{([^{}]+)\}/g)]
      .map(match => match[1])
      .filter(name => !supported.has(name))
    return unknown.length ? [`${label}模板包含未知占位符：${[...new Set(unknown)].join('、')}`] : []
  })
})

const applyConfigToForm = (cfg: Record<string, any>) => {
  const security = cfg.security || {}
  securityUsername.value = security.username ?? ''
  securityPasswordConfigured.value = !!(security.password && security.password !== '')
  securityPassword.value = displaySecret(security.password)
  securitySecretKeyConfigured.value = !!(security.secret_key && security.secret_key !== '')
  securitySecretKey.value = displaySecret(security.secret_key)
  securityAlgorithm.value = security.algorithm ?? ''
  securityAccessTokenExpireMinutes.value = security.access_token_expire_minutes ?? null
  securityRefreshTokenExpireDays.value = security.refresh_token_expire_days ?? null

  const tmdb = cfg.tmdb || {}
  tmdbApiKeyConfigured.value = !!(tmdb.api_key && tmdb.api_key !== '')
  tmdbApiKey.value = displaySecret(tmdb.api_key)
  tmdbLanguage.value = tmdb.language ?? ''
  tmdbApiDomain.value = tmdb.api_domain ?? ''
  tmdbImageDomain.value = tmdb.image_domain ?? ''
  const hasCustomTmdbDomain = isCustomTmdbDomain(tmdbApiDomain.value, DEFAULT_TMDB_API_DOMAIN)
    || isCustomTmdbDomain(tmdbImageDomain.value, DEFAULT_TMDB_IMAGE_DOMAIN)
  tmdbAdvancedSection.value = hasCustomTmdbDomain ? 'domains' : undefined
  isDefaultTmdbKey.value = !!tmdb._is_default_key

  // downloader 节：后端类型 + Transmission/Aria2 连接信息
  const dl = cfg.downloader || {}
  const dlActive = dl.active || 'qbittorrent'
  if (dlActive === 'transmission' || dlActive === 'aria2') downloaderType.value = dlActive
  else downloaderType.value = 'qbittorrent'
  const tmDl = dl.transmission || {}
  tmHost.value = tmDl.host ?? ''
  tmUsername.value = tmDl.username ?? ''
  tmPasswordConfigured.value = !!(tmDl.password && tmDl.password !== '')
  tmPassword.value = displaySecret(tmDl.password)
  const ariaDl = dl.aria2 || {}
  aria2Host.value = ariaDl.host ?? ''
  aria2SecretConfigured.value = !!(ariaDl.secret && ariaDl.secret !== '')
  aria2Secret.value = displaySecret(ariaDl.secret)

  const qb = cfg.qbittorrent || {}
  qbHost.value = qb.host ?? ''
  qbUsername.value = qb.username ?? ''
  qbPasswordConfigured.value = !!(qb.password && qb.password !== '')
  qbPassword.value = displaySecret(qb.password)
  qbApiKeyConfigured.value = !!(qb.api_key && qb.api_key !== '')
  qbApiKey.value = displaySecret(qb.api_key)
  const fileHandling = qb.file_handling || {}
  qbUseCopy.value = fileHandling.use_copy ?? false
  qbCopyDeleteOnComplete.value = fileHandling.copy_delete_on_complete ?? false
  const seeding = qb.seeding || {}
  qbSeedingLimitRatio.value = seeding.limit_ratio ?? null
  qbSeedingDeleteOnRatioReached.value = seeding.delete_on_ratio_reached ?? false
  qbSeedingDeleteFiles.value = seeding.delete_files ?? false

  const piratebay = cfg.piratebay || {}
  piratebayUrl.value = piratebay.url ?? ''
  piratebayParams.value = piratebay.params ?? ''

  const animeGarden = cfg.anime_garden || {}
  animeGardenUrl.value = animeGarden.url ?? ''
  animeGardenPageSize.value = animeGarden.page_size ?? null

  const bangumi = cfg.bangumi || {}
  bangumiApiUrl.value = bangumi.api_url ?? ''

  const subtitle = cfg.subtitle || {}
  const assrt = subtitle.assrt || {}
  assrtTokenConfigured.value = !!(assrt.token && assrt.token !== '')
  assrtToken.value = displaySecret(assrt.token)
  assrtBaseUrl.value = assrt.base_url ?? ''
  isDefaultAssrtToken.value = !!assrt._is_default_token

  const pathsCfg = cfg.paths || {}
  pathsDownloadRootPath.value = pathsCfg.download_root_path ?? ''
  pathsTargetRootPath.value = pathsCfg.target_root_path ?? ''
  pathsRootPath.value = pathsCfg.root_path ?? ''
  pathsDefaultDownloadPath.value = pathsCfg.default_download_path ?? ''
  pathsMovieDownloadPath.value = pathsCfg.movie_download_path ?? ''
  pathsTvDownloadPath.value = pathsCfg.tv_download_path ?? ''
  pathsAnimeDownloadPath.value = pathsCfg.anime_download_path ?? ''
  pathsTempDownloadPath.value = pathsCfg.temp_download_path ?? ''
  pathsDefaultTargetPath.value = pathsCfg.default_target_path ?? ''
  pathsMovieTargetPath.value = pathsCfg.movie_target_path ?? ''
  pathsTvTargetPath.value = pathsCfg.tv_target_path ?? ''
  pathsAnimeTargetPath.value = pathsCfg.anime_target_path ?? ''

  const smartRename = cfg.smart_rename || {}
  smartRenameMovie.value = smartRename.movie || DEFAULT_RENAME_TEMPLATES.movie
  smartRenameTv.value = smartRename.tv || DEFAULT_RENAME_TEMPLATES.tv
  smartRenameAnime.value = smartRename.anime || DEFAULT_RENAME_TEMPLATES.anime

  const trackers = cfg.trackers
  trackersText.value = Array.isArray(trackers) ? trackers.join('\n') : ''
}

const loadConfig = async () => {
  if (hasUnsavedConfig.value && !window.confirm('当前设置有未保存的修改，重新加载会丢弃这些修改。继续吗？')) return
  loadingConfig.value = true
  try {
    const res = await getConfigApiV1SystemConfigGet()
    const data = (res as any)?.data || {}
    originalConfig.value = data && typeof data === 'object' ? data : {}
    applyConfigToForm(originalConfig.value)
    configFormSnapshot.value = configFormState.value
  } catch {
    toast.error('加载配置失败')
    originalConfig.value = {}
  } finally {
    loadingConfig.value = false
  }
}

const configFormState = computed(() => JSON.stringify({
  securityUsername: securityUsername.value,
  securityPassword: securityPassword.value,
  securitySecretKey: securitySecretKey.value,
  securityAlgorithm: securityAlgorithm.value,
  securityAccessTokenExpireMinutes: securityAccessTokenExpireMinutes.value,
  securityRefreshTokenExpireDays: securityRefreshTokenExpireDays.value,
  tmdbApiKey: tmdbApiKey.value,
  tmdbLanguage: tmdbLanguage.value,
  tmdbApiDomain: tmdbApiDomain.value,
  tmdbImageDomain: tmdbImageDomain.value,
  downloaderType: downloaderType.value,
  tmHost: tmHost.value,
  tmUsername: tmUsername.value,
  tmPassword: tmPassword.value,
  aria2Host: aria2Host.value,
  aria2Secret: aria2Secret.value,
  qbHost: qbHost.value,
  qbUsername: qbUsername.value,
  qbPassword: qbPassword.value,
  qbApiKey: qbApiKey.value,
  qbUseCopy: qbUseCopy.value,
  qbCopyDeleteOnComplete: qbCopyDeleteOnComplete.value,
  qbSeedingLimitRatio: qbSeedingLimitRatio.value,
  qbSeedingDeleteOnRatioReached: qbSeedingDeleteOnRatioReached.value,
  qbSeedingDeleteFiles: qbSeedingDeleteFiles.value,
  piratebayUrl: piratebayUrl.value,
  piratebayParams: piratebayParams.value,
  animeGardenUrl: animeGardenUrl.value,
  animeGardenPageSize: animeGardenPageSize.value,
  bangumiApiUrl: bangumiApiUrl.value,
  assrtToken: assrtToken.value,
  assrtBaseUrl: assrtBaseUrl.value,
  pathsDownloadRootPath: pathsDownloadRootPath.value,
  pathsTargetRootPath: pathsTargetRootPath.value,
  pathsRootPath: pathsRootPath.value,
  pathsDefaultDownloadPath: pathsDefaultDownloadPath.value,
  pathsMovieDownloadPath: pathsMovieDownloadPath.value,
  pathsTvDownloadPath: pathsTvDownloadPath.value,
  pathsAnimeDownloadPath: pathsAnimeDownloadPath.value,
  pathsTempDownloadPath: pathsTempDownloadPath.value,
  pathsDefaultTargetPath: pathsDefaultTargetPath.value,
  pathsMovieTargetPath: pathsMovieTargetPath.value,
  pathsTvTargetPath: pathsTvTargetPath.value,
  pathsAnimeTargetPath: pathsAnimeTargetPath.value,
  smartRenameMovie: smartRenameMovie.value,
  smartRenameTv: smartRenameTv.value,
  smartRenameAnime: smartRenameAnime.value,
  trackersText: trackersText.value,
}))
const configFormSnapshot = ref('')
const hasUnsavedConfig = computed(() => configFormSnapshot.value !== '' && configFormState.value !== configFormSnapshot.value)

const saveConfig = async () => {
  const cfg: Record<string, any> = JSON.parse(JSON.stringify(originalConfig.value || {})) as any

  cfg.security = cfg.security || {}
  cfg.security.username = securityUsername.value
  const passwordToSave = saveSecret(securityPassword.value, securityPasswordConfigured.value)
  cfg.security.password = passwordToSave !== MASKED ? await sha256(passwordToSave) : passwordToSave
  cfg.security.secret_key = saveSecret(securitySecretKey.value, securitySecretKeyConfigured.value)
  cfg.security.algorithm = securityAlgorithm.value
  if (securityAccessTokenExpireMinutes.value != null) {
    cfg.security.access_token_expire_minutes = securityAccessTokenExpireMinutes.value
  }
  if (securityRefreshTokenExpireDays.value != null) {
    cfg.security.refresh_token_expire_days = securityRefreshTokenExpireDays.value
  }

  // JWT 密钥不允许为空或太短
  const finalSecretKey = cfg.security.secret_key !== MASKED ? cfg.security.secret_key : (securitySecretKeyConfigured.value ? 'configured' : '')
  if (!finalSecretKey || finalSecretKey === 'CHANGE_THIS_SECRET_KEY') {
    toast.error('JWT 密钥不能为空或使用默认值，请设置一个安全密钥')
    return
  }
  if (cfg.security.secret_key !== MASKED && finalSecretKey.length < 16) {
    toast.error('JWT 密钥长度至少 16 个字符，请重新生成')
    return
  }
  if (securityAccessTokenExpireMinutes.value == null || !Number.isInteger(securityAccessTokenExpireMinutes.value)
    || securityAccessTokenExpireMinutes.value < 1 || securityAccessTokenExpireMinutes.value > 525600) {
    toast.error('Access Token 过期时间须为 1 至 525600 分钟')
    return
  }
  if (securityRefreshTokenExpireDays.value == null || !Number.isInteger(securityRefreshTokenExpireDays.value)
    || securityRefreshTokenExpireDays.value < 1 || securityRefreshTokenExpireDays.value > 3650) {
    toast.error('Refresh Token 过期时间须为 1 至 3650 天')
    return
  }
  if (invalidTrackerLines.value.length) {
    toast.error(`第 ${invalidTrackerLines.value[0].line} 行 Tracker 地址格式无效`)
    return
  }
  if (invalidRenameTemplates.value.length) {
    toast.error(invalidRenameTemplates.value[0])
    return
  }
  cfg.tmdb = cfg.tmdb || {}
  cfg.tmdb.api_key = saveSecret(tmdbApiKey.value, tmdbApiKeyConfigured.value)
  cfg.tmdb.language = tmdbLanguage.value
  cfg.tmdb.api_domain = tmdbApiDomain.value
  cfg.tmdb.image_domain = tmdbImageDomain.value

  // downloader 节：后端类型 + Transmission/Aria2 连接信息
  cfg.downloader = cfg.downloader || {}
  cfg.downloader.active = downloaderType.value
  cfg.downloader.transmission = cfg.downloader.transmission || {}
  cfg.downloader.transmission.host = tmHost.value
  cfg.downloader.transmission.username = tmUsername.value
  cfg.downloader.transmission.password = saveSecret(tmPassword.value, tmPasswordConfigured.value)
  cfg.downloader.aria2 = cfg.downloader.aria2 || {}
  cfg.downloader.aria2.host = aria2Host.value
  cfg.downloader.aria2.secret = saveSecret(aria2Secret.value, aria2SecretConfigured.value)

  cfg.qbittorrent = cfg.qbittorrent || {}
  cfg.qbittorrent.host = qbHost.value
  cfg.qbittorrent.username = qbUsername.value
  cfg.qbittorrent.password = saveSecret(qbPassword.value, qbPasswordConfigured.value)
  cfg.qbittorrent.api_key = saveSecret(qbApiKey.value, qbApiKeyConfigured.value)
  cfg.qbittorrent.file_handling = cfg.qbittorrent.file_handling || {}
  cfg.qbittorrent.file_handling.use_copy = qbUseCopy.value
  cfg.qbittorrent.file_handling.copy_delete_on_complete = qbCopyDeleteOnComplete.value
  cfg.qbittorrent.seeding = cfg.qbittorrent.seeding || {}
  if (qbSeedingLimitRatio.value != null) {
    cfg.qbittorrent.seeding.limit_ratio = qbSeedingLimitRatio.value
  }
  cfg.qbittorrent.seeding.delete_on_ratio_reached = qbSeedingDeleteOnRatioReached.value
  cfg.qbittorrent.seeding.delete_files = qbSeedingDeleteFiles.value

  cfg.piratebay = cfg.piratebay || {}
  cfg.piratebay.url = piratebayUrl.value
  cfg.piratebay.params = piratebayParams.value

  cfg.anime_garden = cfg.anime_garden || {}
  cfg.anime_garden.url = animeGardenUrl.value
  if (animeGardenPageSize.value != null) {
    cfg.anime_garden.page_size = animeGardenPageSize.value
  }

  cfg.bangumi = cfg.bangumi || {}
  cfg.bangumi.api_url = bangumiApiUrl.value

  cfg.subtitle = cfg.subtitle || {}
  cfg.subtitle.assrt = cfg.subtitle.assrt || {}
  cfg.subtitle.assrt.token = saveSecret(assrtToken.value, assrtTokenConfigured.value)
  cfg.subtitle.assrt.base_url = assrtBaseUrl.value

  delete cfg.database

  cfg.paths = cfg.paths || {}
  cfg.paths.download_root_path = pathsDownloadRootPath.value
  cfg.paths.target_root_path = pathsTargetRootPath.value
  cfg.paths.root_path = pathsRootPath.value
  cfg.paths.default_download_path = pathsDefaultDownloadPath.value
  cfg.paths.movie_download_path = pathsMovieDownloadPath.value
  cfg.paths.tv_download_path = pathsTvDownloadPath.value
  cfg.paths.anime_download_path = pathsAnimeDownloadPath.value
  cfg.paths.temp_download_path = pathsTempDownloadPath.value
  cfg.paths.default_target_path = pathsDefaultTargetPath.value
  cfg.paths.movie_target_path = pathsMovieTargetPath.value
  cfg.paths.tv_target_path = pathsTvTargetPath.value
  cfg.paths.anime_target_path = pathsAnimeTargetPath.value

  cfg.smart_rename = cfg.smart_rename || {}
  cfg.smart_rename.movie = smartRenameMovie.value
  cfg.smart_rename.tv = smartRenameTv.value
  cfg.smart_rename.anime = smartRenameAnime.value

  const lines = (trackersText.value || '').split('\n').map((t) => t.trim()).filter(Boolean)
  cfg.trackers = [...new Set(lines)]

  savingConfig.value = true
  try {
    await saveConfigApiV1SystemConfigPut(cfg)
    originalConfig.value = cfg
    securitySecretKeyConfigured.value = !!cfg.security.secret_key
    configFormSnapshot.value = configFormState.value
    toast.success('配置已保存')
  } catch (e: any) {
    toast.error(e?.message || '保存失败')
  } finally {
    savingConfig.value = false
  }
}

const testTmdb = async () => {
  const testedConfig = originalConfig.value?.tmdb
  testing.tmdb = true
  testResults.tmdb = null
  try {
    const res = await getTrendingMoviesApiV1TmdbTrendingMovieGet({ page: 1, window: 'week' })
    const data = (res as any)?.data
    const items = data?.results || data?.items || data?.data?.results || []
    toast.success(`TMDB 连接正常${Array.isArray(items) ? `（返回 ${items.length} 条）` : ''}`)
    if (originalConfig.value?.tmdb === testedConfig) testResults.tmdb = true
  } catch (e: any) {
    toast.error(e?.message || 'TMDB 连接失败')
    if (originalConfig.value?.tmdb === testedConfig) testResults.tmdb = false
  } finally {
    testing.tmdb = false
  }
}

const testPirateBay = async () => {
  testing.piratebay = true
  testResults.piratebay = null
  try {
    const res = await searchTorrentsApiV1PiratebaySearchGet({ q: 'test' })
    const data = (res as any)?.data
    const list = data?.data ?? data ?? []
    toast.success(`海盗湾连接正常${Array.isArray(list) ? `（返回 ${list.length} 条）` : ''}`)
    testResults.piratebay = true
  } catch (e: any) {
    toast.error(e?.message || '海盗湾连接失败')
    testResults.piratebay = false
  } finally {
    testing.piratebay = false
  }
}

const testAnimeGarden = async () => {
  testing.animeGarden = true
  testResults.animeGarden = null
  try {
    const res = await animeGardenTeams()
    const data = (res as any)?.data
    const list = data?.data ?? data ?? []
    toast.success(`动漫花园连接正常${Array.isArray(list) ? `（返回 ${list.length} 条字幕组）` : ''}`)
    testResults.animeGarden = true
  } catch (e: any) {
    toast.error(e?.message || '动漫花园连接失败')
    testResults.animeGarden = false
  } finally {
    testing.animeGarden = false
  }
}

const testAssrt = async () => {
  testing.assrt = true
  testResults.assrt = null
  try {
    const res = await assrtQuota()
    const data = (res as any)?.data
    const quota = data?.data?.quota ?? data?.quota
    toast.success(`ASSRT 连接正常${quota != null ? `（配额 ${quota}）` : ''}`)
    testResults.assrt = true
  } catch (e: any) {
    toast.error(e?.message || 'ASSRT 连接失败')
    testResults.assrt = false
  } finally {
    testing.assrt = false
  }
}

const DOWNLOADER_LABEL: Record<DownloaderType, string> = {
  qbittorrent: 'qBittorrent',
  transmission: 'Transmission',
  aria2: 'Aria2',
}

const testQb = async () => {
  testing.qb = true
  testResults.qb = null
  const label = DOWNLOADER_LABEL[savedDownloaderType.value] || '下载器'
  try {
    const res = await checkConnectionApiV1MagnetCheckGet()
    const data = (res as any)?.data
    const ok = data?.data ?? data
    if (ok) {
      toast.success(`${label} 连接正常`)
      testResults.qb = true
    } else {
      toast.error(`${label} 连接失败（请检查 host/账号密码/网络）`)
      testResults.qb = false
    }
  } catch (e: any) {
    toast.error(e?.message || `${label} 连接失败`)
    testResults.qb = false
  } finally {
    testing.qb = false
  }
}

const testAllConnections = async () => {
  if (testing.all) return
  testing.all = true
  try {
    await testTmdb()
    await testPirateBay()
    await testAnimeGarden()
    await testAssrt()
    await testQb()
  } finally {
    testing.all = false
  }
}

const onKeydownSaveConfig = (e: KeyboardEvent) => {
  // 尽力拦截 Ctrl+S / Cmd+S 保存配置（部分浏览器/系统可能仍会抢占）
  const key = (e.key || '').toLowerCase()
  if ((e.ctrlKey || e.metaKey) && key === 's') {
    e.preventDefault()
    if (savingConfig.value || loadingConfig.value) return
    saveConfig()
  }
}

// --- 偏好（localStorage）---
const theme = ref<Theme>('system')
const defaultSearchSource = ref<SearchSource>('piratebay')
const defaultType = ref<DefaultType>('tv')
const { showZongzibayChan, init: initChan, setShowChan } = useZongzibayChan()

const applyTheme = (v: Theme) => {
  const root = document.documentElement
  if (v === 'dark') {
    root.classList.add('dark')
  } else if (v === 'light') {
    root.classList.remove('dark')
  } else {
    const prefersDark = typeof window !== 'undefined' && window.matchMedia('(prefers-color-scheme: dark)').matches
    if (prefersDark) root.classList.add('dark')
    else root.classList.remove('dark')
  }
}

const setTheme = (v: Theme) => {
  theme.value = v
  if (typeof localStorage !== 'undefined') localStorage.setItem(THEME_KEY, v)
  applyTheme(v)
}

const setDefaultSearchSource = (v: SearchSource) => {
  defaultSearchSource.value = v
  if (typeof localStorage !== 'undefined') localStorage.setItem(DEFAULT_SEARCH_SOURCE_KEY, v)
}

const setDefaultType = (v: DefaultType) => {
  defaultType.value = v
  if (typeof localStorage !== 'undefined') localStorage.setItem(DEFAULT_TYPE_KEY, v)
}


// --- API Token 管理 ---
interface ApiTokenItem {
  id: number
  name: string
  scopes: string
  is_active: boolean
  last_used_at: string | null
  created_at: string
  expires_at: string | null
}

const apiTokens = ref<ApiTokenItem[]>([])
const apiTokensTotal = ref(0)
const apiTokensLoading = ref(false)

const newTokenName = ref('')
const newTokenScopes = ref('read')
const newTokenExpiryDays = ref<number | null>(null)
const creating = ref(false)

const isScopeMenuOpen = ref(false)
const scopeMenuRef = ref<HTMLElement | null>(null)
onClickOutside(scopeMenuRef, () => {
  isScopeMenuOpen.value = false
})

const scopeOptions = [
  { value: 'read', label: '只读', desc: '只读 — 查看下载列表、搜索媒体信息' },
  { value: 'search', label: '搜索', desc: '搜索 — 只读 + 搜索种子和字幕' },
  { value: 'download', label: '完整', desc: '完整 — 搜索 + 添加/取消下载任务' },
] as const

const scopeLabels: Record<string, string> = Object.fromEntries(
  scopeOptions.map((o) => [o.value, o.desc]),
)

const selectedScopeLabel = computed(
  () => scopeOptions.find((o) => o.value === newTokenScopes.value)?.label ?? newTokenScopes.value,
)

function selectScope(value: string) {
  newTokenScopes.value = value
  isScopeMenuOpen.value = false
}

// 新创建的 token（完整 token 仅展示一次）
const createdToken = ref<{ id: number; name: string; token: string; scopes: string; expires_at: string | null; masked: string } | null>(null)
const showFullToken = ref(false)
const createdTokenDialogOpen = ref(false)

function closeCreatedTokenDialog() {
  createdTokenDialogOpen.value = false
  createdToken.value = null
  showFullToken.value = false
}

function onCreatedTokenDialogOpenChange(open: boolean) {
  if (!open) closeCreatedTokenDialog()
  else createdTokenDialogOpen.value = true
}

const deleteTokenDialogOpen = ref(false)
const tokenToDelete = ref<{ id: number; name: string } | null>(null)
const deletingToken = ref(false)

async function loadApiTokens() {
  apiTokensLoading.value = true
  try {
    const res = await getApiTokens({ page: 1, page_size: 100 })
    const data = (res as any)?.data
    apiTokens.value = data?.items ?? []
    apiTokensTotal.value = data?.total ?? 0
  } catch {
    // 静默失败
  } finally {
    apiTokensLoading.value = false
  }
}

async function handleCreateToken() {
  if (!newTokenName.value.trim()) return
  creating.value = true
  try {
    const res = await createApiToken({
      name: newTokenName.value.trim(),
      scopes: newTokenScopes.value,
      expires_in_days: newTokenExpiryDays.value ?? null,
    })
    const data = (res as any)?.data
    if (data) {
      createdToken.value = data
      showFullToken.value = true
      createdTokenDialogOpen.value = true
    }
    newTokenName.value = ''
    newTokenScopes.value = 'read'
    newTokenExpiryDays.value = null
    await loadApiTokens()
  } catch (e: any) {
    toast.error(e?.message || '创建失败')
  } finally {
    creating.value = false
  }
}

async function handleToggleToken(tokenId: number, isActive: boolean) {
  try {
    await toggleApiToken(tokenId, isActive)
    await loadApiTokens()
    toast.success(isActive ? '已启用' : '已禁用')
  } catch (e: any) {
    toast.error(e?.message || '操作失败')
  }
}

function openDeleteTokenDialog(tokenId: number, name: string) {
  tokenToDelete.value = { id: tokenId, name }
  deleteTokenDialogOpen.value = true
}

async function confirmDeleteToken() {
  if (!tokenToDelete.value) return
  deletingToken.value = true
  try {
    await deleteApiToken(tokenToDelete.value.id)
    await loadApiTokens()
    toast.success('令牌已删除')
    deleteTokenDialogOpen.value = false
    tokenToDelete.value = null
  } catch (e: any) {
    toast.error(e?.message || '删除失败')
  } finally {
    deletingToken.value = false
  }
}

function copyTokenToClipboard(token: string) {
  navigator.clipboard.writeText(token).then(() => {
    toast.success('令牌已复制到剪贴板')
  }).catch(() => {
    toast.error('复制失败，请手动复制')
  })
}

function copyMcpConfig(token: string) {
  const host = typeof window !== 'undefined' ? window.location.origin : 'http://localhost:8000'
  const config = JSON.stringify({
    mcpServers: {
      zongzibay: {
        url: `${host}/mcp/sse`,
        headers: {
          Authorization: `Bearer ${token}`,
        },
      },
    },
  }, null, 2)
  navigator.clipboard.writeText(config).then(() => {
    toast.success('MCP 配置已复制到剪贴板')
  }).catch(() => {
    toast.error('复制失败')
  })
}

const mcpSseUrl = computed(() => {
  const host = typeof window !== 'undefined' ? window.location.origin : ''
  return `${host}/mcp/sse`
})

const isApiTokenTab = computed(() => activeTab.value === 'apitokens')

watch(activeTab, (tab) => {
  if (tab === 'apitokens') loadApiTokens()
})

onMounted(async () => {
  if (typeof localStorage === 'undefined') return
  const t = localStorage.getItem(THEME_KEY) as Theme | null
  if (t && ['light', 'dark', 'system'].includes(t)) {
    theme.value = t
    applyTheme(t)
  } else {
    applyTheme('system')
  }
  const s = localStorage.getItem(DEFAULT_SEARCH_SOURCE_KEY) as SearchSource | null
  if (s && (s === 'piratebay' || s === 'anime' || s === 'assrt')) defaultSearchSource.value = s
  const d = localStorage.getItem(DEFAULT_TYPE_KEY) as DefaultType | null
  if (d && (d === 'movie' || d === 'tv')) defaultType.value = d

  initChan()
  loadConfig()

  // 快捷键：Ctrl+S / Cmd+S 保存配置
  if (typeof window !== 'undefined') {
    window.addEventListener('keydown', onKeydownSaveConfig, { capture: true })
  }
})

let systemThemeMedia: MediaQueryList | null = null
const systemThemeHandler = () => {
  if (theme.value === 'system') applyTheme('system')
}
onMounted(() => {
  if (typeof window === 'undefined') return
  systemThemeMedia = window.matchMedia('(prefers-color-scheme: dark)')
  systemThemeMedia.addEventListener('change', systemThemeHandler)
})
onUnmounted(() => {
  if (systemThemeMedia) systemThemeMedia.removeEventListener('change', systemThemeHandler)
  if (typeof window !== 'undefined') {
    window.removeEventListener('keydown', onKeydownSaveConfig, { capture: true } as any)
  }
})
</script>

<template>
  <div class="space-y-4 sm:space-y-6">
    <h1 class="text-2xl font-semibold tracking-tight">设置</h1>

    <div class="flex flex-col gap-4 sm:gap-6 lg:flex-row lg:items-start">
      <nav aria-label="设置分类" class="lg:sticky lg:top-20 lg:w-52 lg:shrink-0">
        <div class="relative sm:hidden">
          <component :is="activeSection?.icon" class="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-primary" aria-hidden="true" />
          <select v-model="activeTab" class="form-field h-11 appearance-none ps-10 pe-10" aria-label="设置分类">
            <option v-for="tab in SETTINGS_TABS" :key="tab.id" :value="tab.id">{{ tab.label }}</option>
          </select>
          <ChevronDown class="pointer-events-none absolute end-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
        </div>
        <div class="hidden flex-wrap gap-1.5 rounded-xl border border-border bg-card p-1.5 sm:flex lg:flex-col">
          <button
            v-for="tab in SETTINGS_TABS"
            :key="tab.id"
            type="button"
            class="flex flex-1 min-w-[calc(33.333%-0.5rem)] cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 py-2 text-sm font-medium transition-colors sm:min-w-0 lg:w-full lg:flex-none lg:justify-start"
            :aria-current="activeTab === tab.id ? 'true' : undefined"
            :class="activeTab === tab.id
              ? 'bg-primary text-primary-foreground'
              : 'text-muted-foreground hover:bg-muted hover:text-foreground'"
            @click="activeTab = tab.id"
          >
            <component :is="tab.icon" class="h-4 w-4 shrink-0" />
            {{ tab.label }}
          </button>
        </div>
      </nav>

      <!-- 内容区 -->
      <div class="min-w-0 flex-1 space-y-6 max-sm:[&_input.form-field]:min-h-11">

    <!-- 偏好 -->
    <section v-show="activeTab === 'prefs'" class="rounded-xl border border-border bg-card p-5 sm:p-7 space-y-5">
      <div class="space-y-5">
        <div class="space-y-3">
          <Label><Monitor class="size-4 text-muted-foreground" aria-hidden="true" />主题</Label>
          <div class="flex flex-wrap gap-2">
            <Button
              :variant="theme === 'light' ? 'default' : 'outline'"
              @click="setTheme('light')"
            >
              浅色
            </Button>
            <Button
              :variant="theme === 'dark' ? 'default' : 'outline'"
              @click="setTheme('dark')"
            >
              深色
            </Button>
            <Button
              :variant="theme === 'system' ? 'default' : 'outline'"
              @click="setTheme('system')"
            >
              跟随系统
            </Button>
          </div>
        </div>
        <div class="space-y-3">
          <Label><Search class="size-4 text-muted-foreground" aria-hidden="true" />推荐页 / 搜索跳转默认来源</Label>
          <div class="flex flex-wrap gap-2">
            <Button
              :variant="defaultSearchSource === 'piratebay' ? 'default' : 'outline'"
              @click="setDefaultSearchSource('piratebay')"
            >
              海盗湾
            </Button>
            <Button
              :variant="defaultSearchSource === 'anime' ? 'default' : 'outline'"
              @click="setDefaultSearchSource('anime')"
            >
              动漫花园
            </Button>
            <Button
              :variant="defaultSearchSource === 'assrt' ? 'default' : 'outline'"
              @click="setDefaultSearchSource('assrt')"
            >
              ASSRT字幕站
            </Button>
          </div>
        </div>
        <div class="space-y-3">
          <Label><Film class="size-4 text-muted-foreground" aria-hidden="true" />首页默认类型</Label>
          <div class="flex flex-wrap gap-2">
            <Button
              :variant="defaultType === 'movie' ? 'default' : 'outline'"
              @click="setDefaultType('movie')"
            >
              电影
            </Button>
            <Button
              :variant="defaultType === 'tv' ? 'default' : 'outline'"
              @click="setDefaultType('tv')"
            >
              剧集
            </Button>
          </div>
        </div>
        <div class="space-y-2">
          <div class="flex items-center justify-between">
            <div>
              <Label class="text-sm">显示粽子娘</Label>
              <p class="text-xs text-muted-foreground mt-0.5">关闭后登录页、引导页及主页面右下角的粽子娘角色图片将被隐藏</p>
            </div>
            <button
              type="button"
              class="relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200"
              :class="showZongzibayChan ? 'bg-primary' : 'bg-muted-foreground/30'"
              @click="setShowChan(!showZongzibayChan)"
            >
              <span
              class="pointer-events-none inline-block h-5 w-5 rounded-full bg-white transform transition-transform duration-200"
                :class="showZongzibayChan ? 'translate-x-5' : 'translate-x-0'"
              />
            </button>
          </div>
        </div>
      </div>
    </section>

    <!-- 系统配置（可编辑并保存到服务端 config 文件） -->
    <!-- 用 div 而非 form：多组密码/密钥字段放进同一 form 会触发 Chrome 密码表单启发式警告 -->
    <div v-if="isConfigTab">
    <section class="space-y-5 rounded-xl border border-border bg-card p-4 sm:p-7" aria-labelledby="settings-panel-title">
      <header class="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <h2 id="settings-panel-title" class="flex items-center gap-2 text-lg font-semibold">
          <component :is="activeSection?.icon" class="size-5 shrink-0 text-primary" aria-hidden="true" />
          {{ activeTabLabel }}
        </h2>
        <div v-if="activeTab === 'tmdb'" class="flex flex-wrap items-center gap-x-3 gap-y-2">
          <p aria-live="polite" class="text-sm">
            <span v-if="tmdbConfigChanged" class="text-muted-foreground">测试使用已保存的配置</span>
            <span v-else-if="testResults.tmdb === true" class="flex items-center gap-1.5 text-foreground">
              <CheckCircle class="size-4 text-primary" />连接正常
            </span>
            <span v-else-if="testResults.tmdb === false" class="flex items-center gap-1.5 text-destructive">
              <XCircle class="size-4" />连接失败
            </span>
          </p>
          <Button
            variant="outline"
            type="button"
            class="max-sm:h-11"
            :disabled="testing.tmdb || testing.all || loadingConfig || savingConfig || applyingDefaults.tmdb"
            @click="testTmdb"
          >
            <Loader v-if="testing.tmdb" class="size-4 animate-spin" />
            <Plug v-else class="size-4" />
            {{ testing.tmdb ? '测试中…' : '测试连接' }}
          </Button>
        </div>
        <div v-else-if="activeTab === 'qb'" class="flex items-center gap-1">
          <Button
            variant="outline"
            type="button"
            class="max-sm:h-11"
            :disabled="testing.qb || testing.all || loadingConfig || savingConfig"
            @click="testQb"
          >
            <Loader v-if="testing.qb" class="size-4 animate-spin" aria-hidden="true" />
            <CheckCircle v-else-if="testResults.qb === true" class="size-4 text-primary" aria-hidden="true" />
            <XCircle v-else-if="testResults.qb === false" class="size-4 text-destructive" aria-hidden="true" />
            <Plug v-else class="size-4" aria-hidden="true" />
            {{ testing.qb ? '测试中…' : '测试连接' }}
          </Button>
          <span role="status" class="sr-only">
            {{ testResults.qb === true ? '连接正常' : testResults.qb === false ? '连接失败' : '' }}
          </span>
          <SettingsHelp label="连接测试说明">
            测试使用已保存的 {{ DOWNLOADER_LABEL[savedDownloaderType] }} 配置。修改后请先保存。
          </SettingsHelp>
        </div>
      </header>
      <div class="flex flex-col gap-5">
        <div v-show="activeTab === 'services'" class="space-y-3 border-b border-border/50 pb-5">
          <h3 class="flex items-center gap-2 text-sm font-semibold"><Plug class="size-4 text-muted-foreground" aria-hidden="true" />连接测试</h3>
          <p class="text-xs text-muted-foreground">连接测试使用已保存的配置。修改服务地址或密钥后，请先保存再测试。</p>
          <div class="flex flex-wrap gap-2">
            <Button
              variant="outline"
              class="min-w-24"
              type="button"
              :disabled="testing.all || loadingConfig"
              @click="testAllConnections"
            >
              <Loader v-if="testing.all" class="mr-1 h-3 w-3 animate-spin" />
              {{ testing.all ? '测试中…' : '测试全部' }}
            </Button>
            <Button variant="secondary" type="button" :disabled="testing.tmdb" @click="testTmdb">
              <Loader v-if="testing.tmdb" class="mr-1 h-3 w-3 animate-spin" />
              TMDB
              <CheckCircle v-if="testResults.tmdb === true" class="ml-1 h-3.5 w-3.5 text-green-500" />
              <XCircle v-if="testResults.tmdb === false" class="ml-1 h-3.5 w-3.5 text-red-500" />
            </Button>
            <Button variant="secondary" type="button" :disabled="testing.piratebay" @click="testPirateBay">
              <Loader v-if="testing.piratebay" class="mr-1 h-3 w-3 animate-spin" />
              海盗湾
              <CheckCircle v-if="testResults.piratebay === true" class="ml-1 h-3.5 w-3.5 text-green-500" />
              <XCircle v-if="testResults.piratebay === false" class="ml-1 h-3.5 w-3.5 text-red-500" />
            </Button>
            <Button variant="secondary" type="button" :disabled="testing.animeGarden" @click="testAnimeGarden">
              <Loader v-if="testing.animeGarden" class="mr-1 h-3 w-3 animate-spin" />
              动漫花园
              <CheckCircle v-if="testResults.animeGarden === true" class="ml-1 h-3.5 w-3.5 text-green-500" />
              <XCircle v-if="testResults.animeGarden === false" class="ml-1 h-3.5 w-3.5 text-red-500" />
            </Button>
            <Button variant="secondary" type="button" :disabled="testing.assrt" @click="testAssrt">
              <Loader v-if="testing.assrt" class="mr-1 h-3 w-3 animate-spin" />
              ASSRT
              <CheckCircle v-if="testResults.assrt === true" class="ml-1 h-3.5 w-3.5 text-green-500" />
              <XCircle v-if="testResults.assrt === false" class="ml-1 h-3.5 w-3.5 text-red-500" />
            </Button>
            <Button variant="secondary" type="button" :disabled="testing.qb" @click="testQb">
              <Loader v-if="testing.qb" class="mr-1 h-3 w-3 animate-spin" />
              下载器
              <CheckCircle v-if="testResults.qb === true" class="ml-1 h-3.5 w-3.5 text-green-500" />
              <XCircle v-if="testResults.qb === false" class="ml-1 h-3.5 w-3.5 text-red-500" />
            </Button>
          </div>
        </div>

        <!-- 登录与安全 -->
        <div v-show="activeTab === 'security'" class="space-y-3">
          <p class="text-xs text-muted-foreground">
            用于系统登录认证和 JWT Token 生成，部署前务必修改默认账号与 JWT 密钥。
          </p>
          <p class="text-xs text-muted-foreground">
            密钥仅显示配置状态，留空会保留原值。若通过 Docker 环境变量配置安全项，环境变量优先生效。
          </p>
          <div class="grid gap-4 sm:grid-cols-2">
            <div class="space-y-1">
              <Label><User class="size-4 text-muted-foreground" aria-hidden="true" />用户名</Label>
              <input
                v-model="securityUsername"
                autocomplete="username"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1">
              <Label><LockKeyhole class="size-4 text-muted-foreground" aria-hidden="true" />密码</Label>
              <input
                v-model="securityPassword"
                type="password"
                autocomplete="new-password"
                :placeholder="securityPasswordConfigured ? PLACEHOLDER_CONFIGURED : '请输入登录密码'"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1 sm:col-span-2">
              <Label><Key class="size-4 text-muted-foreground" aria-hidden="true" />JWT 密钥</Label>
              <div class="flex gap-2">
                <input
                  v-model="securitySecretKey"
                  class="form-field h-9 flex-1"
                  :placeholder="securitySecretKeyConfigured ? PLACEHOLDER_CONFIGURED : '请输入至少 16 位随机密钥'"
                  autocomplete="new-password"
                />
                <Button variant="outline" class="shrink-0" @click="generateSecuritySecretKey">
                  <RefreshCw class="w-3.5 h-3.5 mr-1" />随机生成
                </Button>
              </div>
            </div>
            <div class="space-y-1">
              <Label><Braces class="size-4 text-muted-foreground" aria-hidden="true" />算法</Label>
              <input
                v-model="securityAlgorithm"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1">
              <Label><Clock class="size-4 text-muted-foreground" aria-hidden="true" />Token 过期时间（分钟）</Label>
              <input
                v-model.number="securityAccessTokenExpireMinutes"
                type="number"
                min="1"
                max="525600"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1">
              <Label><Clock class="size-4 text-muted-foreground" aria-hidden="true" />Refresh Token 过期时间（天）</Label>
              <input
                v-model.number="securityRefreshTokenExpireDays"
                type="number"
                min="1"
                max="3650"
                class="form-field h-9"
              />
            </div>
          </div>
        </div>

        <!-- TMDB -->
        <div v-show="activeTab === 'tmdb'" class="space-y-4">
          <div class="space-y-2">
            <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
              <div class="flex flex-wrap items-center gap-x-2.5 gap-y-1">
                <Label for="tmdb-api-key"><Key class="size-4 text-muted-foreground" aria-hidden="true" />API Key</Label>
                <span v-if="isDefaultTmdbKey" class="text-sm text-muted-foreground">
                  正在使用项目默认密钥
                </span>
              </div>
              <a
                href="https://www.themoviedb.org/settings/api"
                target="_blank"
                rel="noopener noreferrer"
                class="inline-flex items-center gap-1 text-sm text-muted-foreground underline-offset-4 hover:text-primary hover:underline"
              >
                获取 API Key <ArrowUpRight class="size-3.5" aria-hidden="true" />
              </a>
            </div>
            <div class="flex flex-wrap items-start gap-2 sm:flex-nowrap">
              <Input
                id="tmdb-api-key"
                v-model="tmdbApiKey"
                :placeholder="tmdbApiKeyConfigured ? PLACEHOLDER_CONFIGURED : undefined"
                class="sm:flex-1"
              />
              <Button
                variant="outline"
                type="button"
                :disabled="applyingDefaults.tmdb || applyingDefaults.assrt || loadingConfig || savingConfig"
                @click="applyDefaultTmdbKey"
              >
                {{ applyingDefaults.tmdb ? '应用中…' : '使用项目默认密钥' }}
              </Button>
            </div>
          </div>
          <div class="space-y-2 sm:max-w-xs">
            <Label for="tmdb-language"><Languages class="size-4 text-muted-foreground" aria-hidden="true" />语言</Label>
            <Input id="tmdb-language" v-model="tmdbLanguage" />
          </div>

          <Accordion v-model="tmdbAdvancedSection" type="single" collapsible class="border-t border-border/50">
            <AccordionItem value="domains">
              <AccordionTrigger class="cursor-pointer py-3">高级设置</AccordionTrigger>
              <AccordionContent class="pb-0">
                <div id="tmdb-advanced-fields" class="grid gap-4 sm:grid-cols-2">
                  <div class="space-y-2">
                    <Label for="tmdb-api-domain">API 域名</Label>
                    <Input
                      id="tmdb-api-domain"
                      v-model="tmdbApiDomain"
                      :placeholder="DEFAULT_TMDB_API_DOMAIN"
                    />
                  </div>
                  <div class="space-y-2">
                    <Label for="tmdb-image-domain">图片域名</Label>
                    <Input
                      id="tmdb-image-domain"
                      v-model="tmdbImageDomain"
                      :placeholder="DEFAULT_TMDB_IMAGE_DOMAIN"
                      aria-describedby="tmdb-image-domain-help"
                    />
                    <p id="tmdb-image-domain-help" class="text-sm text-muted-foreground">加载慢时可填写图片代理域名</p>
                  </div>
                </div>
              </AccordionContent>
            </AccordionItem>
          </Accordion>
        </div>

        <!-- 下载器后端 -->
        <div v-show="activeTab === 'qb'" class="space-y-5">
          <RadioGroup v-model="downloaderType" aria-label="下载器类型" class="grid-cols-1 gap-2 sm:grid-cols-3">
            <RadioGroupItem
              v-for="(label, type) in DOWNLOADER_LABEL"
              :key="type"
              :value="type"
              variant="card"
            >
              <DownloaderLogo :downloader="type" />
              <span class="min-w-0 truncate">{{ label }}</span>
            </RadioGroupItem>
          </RadioGroup>

          <template v-if="downloaderType === 'qbittorrent'">
            <div class="grid gap-4 sm:grid-cols-2">
              <div class="space-y-1 sm:col-span-2">
                <div class="flex items-center gap-0.5">
                  <Label for="qb-host"><Globe class="size-4 text-muted-foreground" aria-hidden="true" />WebUI 地址</Label>
                  <SettingsHelp label="WebUI 地址说明">
                    在 qBittorrent 中启用 WebUI，填写它的访问地址，例如 http://localhost:8080。
                  </SettingsHelp>
                </div>
                <input id="qb-host" v-model="qbHost" class="form-field h-9" />
              </div>
              <div class="space-y-2">
                <Label for="qb-username"><User class="size-4 text-muted-foreground" aria-hidden="true" />用户名</Label>
                <input id="qb-username" v-model="qbUsername" autocomplete="off" class="form-field h-9" />
              </div>
              <div class="space-y-2">
                <Label for="qb-password"><LockKeyhole class="size-4 text-muted-foreground" aria-hidden="true" />密码</Label>
                <input
                  id="qb-password"
                  v-model="qbPassword"
                  type="password"
                  autocomplete="off"
                  :placeholder="qbPasswordConfigured ? PLACEHOLDER_CONFIGURED : undefined"
                  class="form-field h-9"
                />
              </div>
            </div>

            <Accordion type="multiple" class="border-t border-border/50">
              <AccordionItem value="api-key" class="border-border/50">
                <AccordionTrigger class="cursor-pointer items-center py-3">
                  <span class="inline-flex items-center gap-2">
                    <Key class="size-4 text-muted-foreground" aria-hidden="true" />
                    API Key
                    <template v-if="qbApiKeyConfigured">
                      <CheckCircle class="size-4 text-primary" aria-hidden="true" />
                      <span class="sr-only">已配置</span>
                    </template>
                  </span>
                </AccordionTrigger>
                <AccordionContent>
                  <div class="flex items-center gap-2">
                    <input
                      v-model="qbApiKey"
                      type="password"
                      autocomplete="off"
                      aria-label="qBittorrent API Key"
                      :placeholder="qbApiKeyConfigured ? PLACEHOLDER_CONFIGURED : 'qbt_…'"
                      class="form-field h-9 flex-1"
                    />
                    <SettingsHelp label="API Key 说明">
                      qBittorrent 5.2.0 起支持使用 API Key 登录。填写后可省略用户名和密码。
                    </SettingsHelp>
                  </div>
                </AccordionContent>
              </AccordionItem>

              <AccordionItem value="file-handling" class="border-border/50">
                <AccordionTrigger class="cursor-pointer items-center py-3">
                  <span class="inline-flex items-center gap-2">
                    <FolderInput class="size-4 text-muted-foreground" aria-hidden="true" />
                    文件归档
                  </span>
                </AccordionTrigger>
                <AccordionContent class="space-y-1">
                  <div class="flex min-h-9 items-center gap-2">
                    <Checkbox id="qb-copy" v-model="qbUseCopy" />
                    <Label for="qb-copy" class="cursor-pointer">复制单文件</Label>
                    <SettingsHelp label="复制单文件说明">
                      单文件复制到归档路径。多文件任务仍由 qBittorrent 移动整个文件夹。
                    </SettingsHelp>
                  </div>
                  <div class="flex min-h-9 items-center gap-2">
                    <Checkbox id="qb-delete-after-copy" v-model="qbCopyDeleteOnComplete" />
                    <Label for="qb-delete-after-copy" class="cursor-pointer gap-2 leading-snug">
                      <TriangleAlert class="size-4 shrink-0 text-destructive" aria-hidden="true" />
                      复制后删除源任务和源文件
                    </Label>
                    <SettingsHelp label="复制后删除说明">仅在开启复制单文件且复制成功后生效。</SettingsHelp>
                  </div>
                </AccordionContent>
              </AccordionItem>

              <AccordionItem value="seeding" class="border-border/50">
                <AccordionTrigger class="cursor-pointer items-center py-3">
                  <span class="inline-flex items-center gap-2">
                    <Repeat2 class="size-4 text-muted-foreground" aria-hidden="true" />
                    做种与清理
                  </span>
                </AccordionTrigger>
                <AccordionContent class="space-y-2">
                  <div class="flex min-h-9 flex-wrap items-center gap-x-3 gap-y-2">
                    <Label for="qb-seeding-ratio">做种分享率上限</Label>
                    <input
                      id="qb-seeding-ratio"
                      v-model.number="qbSeedingLimitRatio"
                      type="number"
                      step="0.1"
                      class="form-field h-9 w-28"
                    />
                  </div>
                  <div class="flex min-h-9 items-center gap-2">
                    <Checkbox id="qb-delete-at-ratio" v-model="qbSeedingDeleteOnRatioReached" />
                    <Label for="qb-delete-at-ratio" class="cursor-pointer">到达上限后删除任务</Label>
                  </div>
                  <div class="flex min-h-9 items-center gap-2">
                    <Checkbox id="qb-delete-files" v-model="qbSeedingDeleteFiles" />
                    <Label for="qb-delete-files" class="cursor-pointer gap-2 leading-snug">
                      <TriangleAlert class="size-4 shrink-0 text-destructive" aria-hidden="true" />
                      删除任务时同时删除本地临时文件
                    </Label>
                  </div>
                </AccordionContent>
              </AccordionItem>
            </Accordion>
          </template>

          <div v-else-if="downloaderType === 'transmission'" class="grid gap-4 sm:grid-cols-2">
            <div class="space-y-1 sm:col-span-2">
              <div class="flex items-center gap-0.5">
                <Label for="transmission-host">RPC 地址</Label>
                <SettingsHelp label="Transmission RPC 说明">
                  在 Transmission 中启用 Web/RPC，并填写对应的地址和认证信息。默认端口为 9091。
                </SettingsHelp>
              </div>
              <input id="transmission-host" v-model="tmHost" placeholder="http://localhost:9091" class="form-field h-9" />
            </div>
            <div class="space-y-2">
              <Label for="transmission-username">用户名</Label>
              <input id="transmission-username" v-model="tmUsername" autocomplete="off" class="form-field h-9" />
            </div>
            <div class="space-y-2">
              <Label for="transmission-password">密码</Label>
              <input
                id="transmission-password"
                v-model="tmPassword"
                type="password"
                autocomplete="off"
                :placeholder="tmPasswordConfigured ? PLACEHOLDER_CONFIGURED : undefined"
                class="form-field h-9"
              />
            </div>
          </div>

          <div v-else class="space-y-4">
            <div class="space-y-2">
              <Label for="aria2-host">RPC 地址</Label>
              <input id="aria2-host" v-model="aria2Host" placeholder="http://localhost:6800" class="form-field h-9" />
            </div>
            <div class="space-y-2">
              <Label for="aria2-secret">RPC Secret</Label>
              <input
                id="aria2-secret"
                v-model="aria2Secret"
                type="password"
                autocomplete="off"
                :placeholder="aria2SecretConfigured ? PLACEHOLDER_CONFIGURED : undefined"
                class="form-field h-9"
              />
            </div>
            <div class="flex items-center gap-1 text-sm text-muted-foreground">
              <Copy class="size-4" aria-hidden="true" />
              归档使用复制模式
              <SettingsHelp label="Aria2 归档说明">
                Aria2 不支持种子内重命名与移动归档，文件将复制到归档路径。
              </SettingsHelp>
            </div>
          </div>
        </div>

        <!-- 其他服务 -->
        <div v-show="activeTab === 'services'" class="space-y-3">
          <p class="text-xs text-muted-foreground">
            海盗湾 / 动漫花园 / ASSRT 字幕等外部服务的接口地址与参数设置，通常保持默认即可使用。
          </p>
          <div class="grid gap-4 sm:grid-cols-2">
            <div class="space-y-1 sm:col-span-2">
              <Label>PirateBay URL</Label>
              <input
                v-model="piratebayUrl"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1 sm:col-span-2">
              <Label>PirateBay 查询参数</Label>
              <input
                v-model="piratebayParams"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1 sm:col-span-2">
              <Label>Anime Garden URL</Label>
              <input
                v-model="animeGardenUrl"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1">
              <Label>Anime Garden 每页数量</Label>
              <input
                v-model.number="animeGardenPageSize"
                type="number"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1 sm:col-span-2">
              <Label>Bangumi API URL</Label>
              <input
                v-model="bangumiApiUrl"
                placeholder="https://api.bgm.tv"
                class="form-field h-9"
              />
              <p class="text-xs text-muted-foreground">
                番剧「本周新番」周历数据来源（bgm.tv），公开接口无需 Token，通常保持默认即可。
              </p>
            </div>
            <div class="space-y-1 sm:col-span-2">
              <Label>ASSRT Token</Label>
              <div class="flex gap-2">
                <input
                  v-model="assrtToken"
                  :placeholder="assrtTokenConfigured ? PLACEHOLDER_CONFIGURED : '请输入 ASSRT Token'"
                  class="form-field h-9 flex-1"
                />
                <Button
                  variant="outline"
                  class="shrink-0"
                  :disabled="applyingDefaults.assrt || applyingDefaults.tmdb"
                  @click="applyDefaultAssrtKey"
                >
                  {{ applyingDefaults.assrt ? '应用中…' : '使用项目默认密钥' }}
                </Button>
              </div>
              <p v-if="isDefaultAssrtToken" class="text-xs text-emerald-500">
                已使用项目提供的默认令牌，你也可以替换为自己的 Token
              </p>
            </div>
            <div class="space-y-1 sm:col-span-2">
              <Label>ASSRT Base URL</Label>
              <input
                v-model="assrtBaseUrl"
                class="form-field h-9"
              />
              <p class="text-xs text-muted-foreground">
                若默认地址访问失败可更换为
                <code class="rounded bg-muted px-1 py-0.5 text-[11px]">https://api.makedie.me</code>
              </p>
            </div>
          </div>
        </div>

        <!-- 路径与数据库 -->
        <div v-show="activeTab === 'paths'" class="space-y-3">
          <p class="text-xs text-muted-foreground">设置页保存的是配置文件值。若部署时使用对应的 ZONGZI_* 环境变量，运行时会优先采用环境变量。</p>
          <p class="text-xs text-muted-foreground">
            下载 / 归档根路径及各分类的具体目录，注意与实际挂载路径、NAS 路径保持一致，避免文件找不到。
            根路径是用于qBittorrent挂在目前前面补全，比如你qBittorrent挂载了/video但是本项目挂载了D:/docker/video那么就填D:/docker，如果一致就不用填留空
          </p>
          <p class="text-xs text-muted-foreground">
            数据库固定为当前
            <code class="rounded bg-muted px-1 py-0.5 text-[11px]">config.yml</code>
            同目录下的
            <code class="rounded bg-muted px-1 py-0.5 text-[11px]">ZongziBay.db</code>
            （如 Docker 下
            <code class="rounded bg-muted px-1 py-0.5 text-[11px]">config/ZongziBay.db</code>
            ），不在此配置。
          </p>
          <div class="grid gap-3 sm:grid-cols-2">
            <div class="space-y-1 sm:col-span-2">
              <Label><FolderDown class="size-4 text-muted-foreground" aria-hidden="true" />下载根路径</Label>
              <input
                v-model="pathsDownloadRootPath"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1 sm:col-span-2">
              <Label><FolderInput class="size-4 text-muted-foreground" aria-hidden="true" />归档根路径</Label>
              <input
                v-model="pathsTargetRootPath"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1 sm:col-span-2">
              <Label><Folder class="size-4 text-muted-foreground" aria-hidden="true" />回退根路径</Label>
              <input
                v-model="pathsRootPath"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1">
              <Label>默认下载路径</Label>
              <input
                v-model="pathsDefaultDownloadPath"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1">
              <Label>电影下载路径</Label>
              <input
                v-model="pathsMovieDownloadPath"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1">
              <Label>剧集下载路径</Label>
              <input
                v-model="pathsTvDownloadPath"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1">
              <Label>番剧下载路径</Label>
              <input
                v-model="pathsAnimeDownloadPath"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1">
              <Label>临时下载路径</Label>
              <input
                v-model="pathsTempDownloadPath"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1">
              <Label>默认归档路径</Label>
              <input
                v-model="pathsDefaultTargetPath"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1">
              <Label>电影归档路径</Label>
              <input
                v-model="pathsMovieTargetPath"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1">
              <Label>剧集归档路径</Label>
              <input
                v-model="pathsTvTargetPath"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1">
              <Label>番剧归档路径</Label>
              <input
                v-model="pathsAnimeTargetPath"
                class="form-field h-9"
              />
            </div>
          </div>
        </div>

        <!-- 智能重命名模板 -->
        <div v-show="activeTab === 'rename'" class="space-y-4">
          <p class="text-xs text-muted-foreground">
            用于磁力解析页的重命名规则。修改模板后可在下方用示例数据实时预览结果，确认无误再保存。
          </p>
          <div class="rounded-md bg-muted/60 p-3 text-xs text-muted-foreground">
            <div class="font-medium text-foreground mb-1.5">占位符说明</div>
            <ul class="space-y-1 list-none">
              <li><code class="bg-muted px-1 rounded">{name}</code> 资源名（TMDB / 自定义标题，如：末日三问）</li>
              <li><code class="bg-muted px-1 rounded">{year}</code> 年份（电影常用，如：2026）</li>
              <li><code class="bg-muted px-1 rounded">{season}</code> 季数（如：1）</li>
              <li><code class="bg-muted px-1 rounded">{ss}</code> 季数补零两位（如：01）</li>
              <li><code class="bg-muted px-1 rounded">{episode}</code> 集数（如：3）</li>
              <li><code class="bg-muted px-1 rounded">{ee}</code> 集数补零两位（如：03）</li>
              <li><code class="bg-muted px-1 rounded">{extra}</code> 额外标记，从原文件名识别 PV/Menu 等；没有则为空</li>
              <li><code class="bg-muted px-1 rounded">{sub_suffix}</code> 字幕语言后缀（如： - CHT）；非字幕文件为空</li>
              <li><code class="bg-muted px-1 rounded">{ext}</code> 扩展名（含点号，如：.mkv、.srt）</li>
            </ul>
          </div>
          <div class="space-y-4">
            <div class="space-y-1">
              <Label><Film class="size-4 text-muted-foreground" aria-hidden="true" />电影模板</Label>
              <input
                v-model="smartRenameMovie"
                class="form-field h-9 font-mono"
                :placeholder="DEFAULT_RENAME_TEMPLATES.movie"
              />
              <p class="text-[11px] font-mono text-muted-foreground break-all">预览：{{ renamePreviewMovie }}</p>
            </div>
            <div class="space-y-1">
              <Label><Tv class="size-4 text-muted-foreground" aria-hidden="true" />剧集模板</Label>
              <input
                v-model="smartRenameTv"
                class="form-field h-9 font-mono"
                :placeholder="DEFAULT_RENAME_TEMPLATES.tv"
              />
              <p class="text-[11px] font-mono text-muted-foreground break-all">预览：{{ renamePreviewTv }}</p>
            </div>
            <div class="space-y-1">
              <Label><Clapperboard class="size-4 text-muted-foreground" aria-hidden="true" />番剧模板</Label>
              <input
                v-model="smartRenameAnime"
                class="form-field h-9 font-mono"
                :placeholder="DEFAULT_RENAME_TEMPLATES.anime"
              />
              <p class="text-[11px] font-mono text-muted-foreground break-all">预览：{{ renamePreviewAnime }}</p>
            </div>
            <p v-if="invalidRenameTemplates.length" class="text-xs text-destructive" role="alert">{{ invalidRenameTemplates.join('；') }}</p>
          </div>
          <div class="border-t border-border pt-4 space-y-3">
            <div>
              <div class="font-medium text-sm text-foreground">测试数据</div>
              <p class="text-xs text-muted-foreground mt-0.5">
                改这里不会写入配置，只用来模拟重命名结果，方便调模板。
              </p>
            </div>
            <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div class="space-y-1">
                <Label class="text-xs">{name} 资源名</Label>
                <input
                  v-model="renamePreviewName"
                  class="form-field h-9"
                />
              </div>
              <div class="space-y-1">
                <Label class="text-xs">{year} 年份</Label>
                <input
                  v-model="renamePreviewYear"
                  class="form-field h-9"
                />
              </div>
              <div class="space-y-1">
                <Label class="text-xs">{season} 季数 → {ss}</Label>
                <input
                  v-model="renamePreviewSeason"
                  class="form-field h-9"
                />
              </div>
              <div class="space-y-1">
                <Label class="text-xs">{episode} 集数 → {ee}</Label>
                <input
                  v-model="renamePreviewEpisode"
                  class="form-field h-9"
                />
              </div>
              <div class="space-y-1">
                <Label class="text-xs">{extra} 额外标记</Label>
                <input
                  v-model="renamePreviewExtra"
                  class="form-field h-9 font-mono"
                  placeholder=" - PV"
                />
              </div>
              <div class="space-y-1">
                <Label class="text-xs">{sub_suffix} 字幕后缀</Label>
                <input
                  v-model="renamePreviewSubSuffix"
                  class="form-field h-9 font-mono"
                  placeholder=" - CHT"
                />
              </div>
              <div class="space-y-1">
                <Label class="text-xs">{ext} 扩展名</Label>
                <input
                  v-model="renamePreviewExt"
                  class="form-field h-9 font-mono"
                  placeholder=".mkv"
                />
              </div>
            </div>
          </div>
        </div>

        <!-- BT Trackers -->
        <div v-show="activeTab === 'trackers'" class="space-y-3">
          <p class="text-xs text-muted-foreground">
            一行一个 Tracker URL，保存后将覆盖 config.yml 中的 trackers 列表。添加更多高质量 Tracker 可提升连接速度。
          </p>
          <textarea
            v-model="trackersText"
            class="form-field min-h-40 py-2 font-mono"
            spellcheck="false"
            placeholder="udp://tracker.opentrackr.org:1337/announce"
          />
          <p v-if="invalidTrackerLines.length" class="text-xs text-destructive" role="alert">请检查第 {{ invalidTrackerLines.map(item => item.line).join('、') }} 行。地址需以 udp://、http:// 或 https:// 开头。</p>
        </div>

      </div>
      <footer class="grid grid-cols-2 gap-2 border-t border-border/50 pt-4 sm:flex sm:justify-end">
        <span v-if="hasUnsavedConfig" class="col-span-2 self-center text-xs text-amber-600 sm:mr-auto">有未保存的修改</span>
        <Button type="button" variant="outline" class="min-w-0 max-sm:h-11 sm:min-w-24" :disabled="loadingConfig || savingConfig" @click="loadConfig">
          <RefreshCw :class="{ 'animate-spin': loadingConfig }" aria-hidden="true" />
          {{ loadingConfig ? '加载中…' : '重新加载' }}
        </Button>
        <Button type="button" class="min-w-0 max-sm:h-11 sm:min-w-24" :disabled="savingConfig || loadingConfig" @click="saveConfig">
          <Loader v-if="savingConfig" class="animate-spin" aria-hidden="true" />
          <Save v-else aria-hidden="true" />
          {{ savingConfig ? '保存中…' : '保存配置' }}
        </Button>
      </footer>
    </section>
    </div>

    <!-- MCP 令牌管理 -->
    <section v-show="activeTab === 'apitokens'" class="rounded-xl border border-border bg-card p-5 sm:p-7 space-y-5">
      <div class="space-y-5">
        <div>
          <p class="text-xs text-muted-foreground">
            MCP 令牌用于外部 AI 服务（如 Claude、Cursor 等）通过 MCP 协议访问 ZongziBay。
            令牌仅在创建时展示一次，请妥善保管。连接地址：<code class="rounded bg-muted px-1 py-0.5 text-[11px]">{{ mcpSseUrl }}</code>
          </p>
        </div>

        <!-- 创建令牌表单 -->
        <div class="rounded-md border border-border p-4 space-y-3">
          <div class="font-medium text-sm">创建新 MCP 令牌</div>
          <div class="grid gap-3 sm:grid-cols-3">
            <div class="space-y-1">
              <Label class="text-xs">名称</Label>
              <input
                v-model="newTokenName"
                placeholder="例如：MCP"
                class="form-field h-9"
              />
            </div>
            <div class="space-y-1">
              <Label class="text-xs">权限</Label>
              <div class="relative" ref="scopeMenuRef">
                <button
                  type="button"
                  class="form-field h-9 flex items-center justify-between hover:bg-accent/50"
                  @click="isScopeMenuOpen = !isScopeMenuOpen"
                >
                  <span>{{ selectedScopeLabel }}</span>
                  <ChevronDown class="h-3.5 w-3.5 opacity-50" />
                </button>
                <div
                  v-if="isScopeMenuOpen"
                  class="absolute left-0 top-full mt-1 z-50 w-full min-w-[14rem] rounded-md border border-border bg-popover text-popover-foreground shadow-overlay animate-in fade-in-0 zoom-in-95"
                >
                  <div class="p-1">
                    <button
                      v-for="opt in scopeOptions"
                      :key="opt.value"
                      type="button"
                      class="relative flex w-full cursor-pointer select-none flex-col items-start rounded-sm px-2 py-1.5 text-left outline-none hover:bg-accent hover:text-accent-foreground"
                      :class="{ 'bg-accent text-accent-foreground': newTokenScopes === opt.value }"
                      @click="selectScope(opt.value)"
                    >
                      <span class="text-sm font-medium">{{ opt.label }}</span>
                      <span class="text-[11px] text-muted-foreground">{{ opt.desc }}</span>
                    </button>
                  </div>
                </div>
              </div>
              <p class="text-[11px] text-muted-foreground">{{ scopeLabels[newTokenScopes] }}</p>
            </div>
            <div class="space-y-1">
              <Label class="text-xs">过期天数（可选）</Label>
              <input
                v-model.number="newTokenExpiryDays"
                type="number"
                min="1"
                max="3650"
                placeholder="留空则永不过期"
                class="form-field h-9"
              />
            </div>
          </div>
          <Button :disabled="creating || !newTokenName.trim()" @click="handleCreateToken">
            <Key v-if="!creating" class="mr-1 h-3.5 w-3.5" />
            <Loader v-if="creating" class="mr-1 h-3.5 w-3.5 animate-spin" />
            {{ creating ? '创建中…' : '创建 MCP 令牌' }}
          </Button>
        </div>

        <!-- 令牌列表 -->
        <div class="space-y-3">
          <div class="flex items-center justify-between">
            <div class="font-medium text-sm">MCP 令牌列表（{{ apiTokensTotal }}）</div>
            <Button size="sm" variant="ghost" class="h-7 text-xs" :disabled="apiTokensLoading" @click="loadApiTokens">
              <RefreshCw :class="['mr-1 h-3 w-3', apiTokensLoading ? 'animate-spin' : '']" />
              刷新
            </Button>
          </div>
          <div v-if="apiTokensLoading && !apiTokens.length" class="text-center py-8 text-sm text-muted-foreground">
            <Loader class="mx-auto h-5 w-5 animate-spin mb-2" />加载中…
          </div>
          <div v-else-if="!apiTokens.length" class="text-center py-8 text-sm text-muted-foreground">
            暂无令牌，请在上方创建第一个 MCP 令牌
          </div>
          <div v-else class="overflow-x-auto">
            <table class="w-full text-sm">
              <thead>
                <tr class="border-b border-border text-left text-xs text-muted-foreground">
                  <th class="py-2 pr-3 font-medium">名称</th>
                  <th class="py-2 pr-3 font-medium">权限</th>
                  <th class="py-2 pr-3 font-medium">状态</th>
                  <th class="py-2 pr-3 font-medium hidden sm:table-cell">创建时间</th>
                  <th class="py-2 pr-3 font-medium hidden sm:table-cell">最后使用</th>
                  <th class="py-2 pr-3 font-medium">过期</th>
                  <th class="py-2 font-medium text-right">操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="t in apiTokens" :key="t.id" class="border-b border-border/50" :class="{ 'opacity-50': !t.is_active }">
                  <td class="py-2.5 pr-3 font-medium">{{ t.name }}</td>
                  <td class="py-2.5 pr-3">
                    <span class="inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium"
                      :class="{
                        'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400': t.scopes === 'read',
                        'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400': t.scopes === 'search',
                        'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400': t.scopes === 'download',
                      }"
                    >{{ { read: '只读', search: '搜索', download: '完整' }[t.scopes] || t.scopes }}</span>
                  </td>
                  <td class="py-2.5 pr-3">
                    <span class="inline-flex items-center gap-1">
                      <span class="h-2 w-2 rounded-full" :class="t.is_active ? 'bg-green-500' : 'bg-gray-400'" />
                      {{ t.is_active ? '启用' : '禁用' }}
                    </span>
                  </td>
                  <td class="py-2.5 pr-3 text-xs text-muted-foreground hidden sm:table-cell">{{ t.created_at }}</td>
                  <td class="py-2.5 pr-3 text-xs text-muted-foreground hidden sm:table-cell">{{ t.last_used_at || '从未使用' }}</td>
                  <td class="py-2.5 pr-3 text-xs">
                    <span v-if="t.expires_at" :class="new Date(t.expires_at) < new Date() ? 'text-red-500' : 'text-muted-foreground'">
                      {{ t.expires_at }}
                    </span>
                    <span v-else class="text-muted-foreground">永不过期</span>
                  </td>
                  <td class="py-2.5 text-right">
                    <div class="flex items-center justify-end gap-0.5">
                      <Button
                        size="sm"
                        variant="ghost"
                        class="h-8 w-8 p-0 text-muted-foreground hover:text-foreground hover:bg-muted"
                        :title="t.is_active ? '禁用' : '启用'"
                        @click="handleToggleToken(t.id, !t.is_active)"
                      >
                        <Ban v-if="t.is_active" class="h-3.5 w-3.5" />
                        <Play v-else class="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        class="h-8 w-8 p-0 text-muted-foreground hover:text-destructive hover:bg-destructive/10"
                        title="删除"
                        @click="openDeleteTokenDialog(t.id, t.name)"
                      >
                        <Trash2 class="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>

    <!-- 关于 -->
    <section v-show="activeTab === 'about'" class="rounded-xl border border-border bg-card p-5 sm:p-7 space-y-5">
      <div class="space-y-3 text-sm text-muted-foreground">
        <p class="flex items-center gap-2.5 text-foreground">
          <img
            src="~/assets/img/zongzibay_logo.svg"
            alt="ZongziBay"
            class="h-7 w-7 shrink-0 object-contain"
          />
          <span>
            <span class="font-medium">粽子湾资源助手</span>
            <span class="text-muted-foreground"> — 聚合磁链搜索、qBittorrent 推送与智能重命名。</span>
          </span>
        </p>
        <div class="flex items-center gap-3 flex-wrap">
          <span>
            当前版本：
            <code class="rounded bg-muted px-1.5 py-0.5 text-xs">{{ serverVersion }}</code>
          </span>
          <Button variant="outline" :disabled="checkingUpdate" @click="checkUpdate">
            <Loader v-if="checkingUpdate" class="mr-1 h-3 w-3 animate-spin" />
            <RefreshCw v-else class="mr-1 h-3 w-3" />
            {{ checkingUpdate ? '检测中…' : '检查更新' }}
          </Button>
        </div>
        <div v-if="updateChecked && latestVersion" class="flex flex-wrap items-center gap-2">
          <template v-if="hasUpdate">
            <ArrowUpCircle class="h-4 w-4 shrink-0 text-orange-500" />
            <span class="text-orange-500">发现新版本 <code class="rounded bg-muted px-1 py-0.5 text-xs">{{ latestVersion }}</code></span>
            <Button :disabled="installingUpdate || ['downloading', 'verifying', 'extracting', 'restarting'].includes(updateStatus?.phase)" @click="installUpdate">
              <Download v-if="!installingUpdate && updateStatus?.phase !== 'downloading'" class="mr-1 h-3 w-3" />
              <Loader v-else class="mr-1 h-3 w-3 animate-spin" />
              {{ updateStatus?.phase === 'downloading' ? `下载中 ${updateStatus.total_bytes ? Math.round(updateStatus.downloaded_bytes / updateStatus.total_bytes * 100) : 0}%` : installingUpdate ? '更新中…' : '下载并安装更新' }}
            </Button>
          </template>
          <template v-else>
            <CheckCircle class="h-4 w-4 shrink-0 text-green-500" />
            <span class="text-green-500">已是最新版本</span>
          </template>
        </div>
        <p v-if="updateStatus?.message" class="text-xs text-muted-foreground">{{ updateStatus.message }}</p>
        <div v-if="updateStatus?.phase === 'downloading'" class="h-1.5 overflow-hidden rounded-full bg-muted">
          <div class="h-full bg-primary transition-[width]" :style="{ width: `${updateStatus.total_bytes ? Math.min(100, updateStatus.downloaded_bytes / updateStatus.total_bytes * 100) : 8}%` }" />
        </div>
        <p v-if="updateStatus?.phase === 'error'" class="text-xs text-destructive">{{ updateStatus.message }}</p>
      </div>
    </section>
      </div>
    </div>
  </div>

  <!-- 默认密钥确认对话框 -->
  <Dialog v-model:open="showDefaultKeyDialog">
    <DialogContent class="max-w-md w-[calc(100vw-1rem)] sm:w-full">
      <DialogHeader>
        <DialogTitle>使用项目默认密钥</DialogTitle>
        <DialogDescription class="space-y-3 text-left">
          <p>
            项目提供的
            <strong class="text-foreground">{{ defaultKeyTarget === 'tmdb' ? 'TMDB' : 'ASSRT' }}</strong>
            密钥为公共密钥，<strong class="text-foreground">请求速率有严格限制</strong>，多人共用时可能触发限流导致
            {{ defaultKeyTarget === 'tmdb' ? '元数据获取' : '字幕搜索' }}失败。
          </p>
          <p>
            建议前往对应官网<strong class="text-foreground">免费申请自己的密钥</strong>以获得更稳定的体验：
          </p>
          <ul class="list-disc list-inside space-y-1 text-xs">
            <li>TMDB：<a href="https://www.themoviedb.org/settings/api" target="_blank" rel="noopener noreferrer" class="text-primary underline">themoviedb.org/settings/api</a></li>
            <li>ASSRT：<a href="https://assrt.net/user" target="_blank" rel="noopener noreferrer" class="text-primary underline">assrt.net/user</a>（注册后在用户面板查看 Token）</li>
          </ul>
          <p class="text-xs">
            详细图文教程请参阅：<a href="https://github.com/PolarWS/ZongziBay/blob/main/docs/api_keys_guide.md" target="_blank" rel="noopener noreferrer" class="text-primary underline">API Key 获取指南</a>
          </p>
          <p class="pt-1">是否确认使用项目默认的 <strong class="text-foreground">{{ defaultKeyTarget === 'tmdb' ? 'TMDB' : 'ASSRT' }}</strong> 密钥？你也可以稍后自行填写自己的密钥。</p>
        </DialogDescription>
      </DialogHeader>
      <div class="flex justify-end gap-3 mt-4">
        <Button variant="outline" :disabled="applyingDefaults.tmdb || applyingDefaults.assrt" @click="showDefaultKeyDialog = false">
          我再想想
        </Button>
        <Button :disabled="applyingDefaults.tmdb || applyingDefaults.assrt" @click="confirmApplyDefaultKeys">
          {{ (defaultKeyTarget === 'tmdb' ? applyingDefaults.tmdb : applyingDefaults.assrt) ? '应用中…' : '确认使用' }}
        </Button>
      </div>
    </DialogContent>
  </Dialog>

  <!-- 删除 MCP 令牌确认 -->
  <Dialog v-model:open="deleteTokenDialogOpen">
    <DialogContent class="max-w-sm overflow-x-hidden w-[calc(100vw-1rem)] sm:w-full">
      <DialogHeader>
        <DialogTitle>删除 MCP 令牌</DialogTitle>
        <DialogDescription>
          确定要删除令牌「{{ tokenToDelete?.name }}」吗？使用该令牌的服务将立即失效，此操作无法撤销。
        </DialogDescription>
      </DialogHeader>
      <div class="flex justify-end gap-3 mt-4">
        <Button variant="outline" :disabled="deletingToken" @click="deleteTokenDialogOpen = false">取消</Button>
        <Button variant="destructive" :disabled="deletingToken" @click="confirmDeleteToken">
          <Loader v-if="deletingToken" class="mr-1 h-3.5 w-3.5 animate-spin" />
          {{ deletingToken ? '删除中…' : '确认删除' }}
        </Button>
      </div>
    </DialogContent>
  </Dialog>

  <!-- MCP 令牌创建成功（仅展示一次） -->
  <Dialog
    :open="createdTokenDialogOpen"
    @update:open="onCreatedTokenDialogOpenChange"
  >
    <DialogContent class="max-w-md w-[calc(100vw-1rem)] sm:w-full gap-5">
      <DialogHeader class="space-y-3 text-left sm:text-left">
        <div class="flex h-11 w-11 items-center justify-center rounded-full bg-emerald-500/10">
          <CheckCircle class="h-5 w-5 text-emerald-500" />
        </div>
        <div class="space-y-1.5">
          <DialogTitle>MCP 令牌已创建</DialogTitle>
          <DialogDescription>
            此令牌只会显示一次，关闭后无法再次查看，请先复制保存。
          </DialogDescription>
        </div>
      </DialogHeader>

      <div v-if="createdToken" class="space-y-4">
        <div class="flex flex-wrap gap-2 text-xs">
          <span class="rounded-md border border-border bg-muted/50 px-2.5 py-1 text-foreground">
            {{ createdToken.name }}
          </span>
          <span class="rounded-md border border-border bg-muted/50 px-2.5 py-1 text-muted-foreground">
            {{ { read: '只读', search: '搜索', download: '完整' }[createdToken.scopes] || createdToken.scopes }}
          </span>
          <span class="rounded-md border border-border bg-muted/50 px-2.5 py-1 text-muted-foreground">
            {{ createdToken.expires_at ? `过期 ${createdToken.expires_at}` : '永不过期' }}
          </span>
        </div>

        <div class="space-y-2">
          <div class="text-xs font-medium text-muted-foreground">令牌</div>
          <div class="rounded-lg border border-border bg-muted/40 p-3">
            <code class="block break-all font-mono text-xs leading-relaxed select-all text-foreground">
              {{ showFullToken ? createdToken.token : createdToken.masked }}
            </code>
          </div>
          <div class="flex gap-2">
            <Button size="sm" variant="outline" class="flex-1" @click="showFullToken = !showFullToken">
              <Eye v-if="!showFullToken" class="h-3.5 w-3.5" />
              <EyeOff v-else class="h-3.5 w-3.5" />
              {{ showFullToken ? '隐藏' : '显示' }}
            </Button>
            <Button size="sm" class="flex-1" @click="copyTokenToClipboard(createdToken.token)">
              <Copy class="h-3.5 w-3.5" />
              复制令牌
            </Button>
          </div>
        </div>

        <div class="rounded-lg border border-dashed border-border bg-muted/20 px-3 py-2.5">
          <p class="text-[11px] leading-relaxed text-muted-foreground mb-2">
            也可一键复制 Cursor / Claude 可用的 MCP 配置。
          </p>
          <Button size="sm" variant="secondary" class="w-full" @click="copyMcpConfig(createdToken.token)">
            <Copy class="h-3.5 w-3.5" />
            复制 MCP 配置
          </Button>
        </div>
      </div>

      <div class="flex justify-end border-t border-border pt-4">
        <Button class="min-w-24" @click="closeCreatedTokenDialog">我已保存</Button>
      </div>
    </DialogContent>
  </Dialog>
</template>
