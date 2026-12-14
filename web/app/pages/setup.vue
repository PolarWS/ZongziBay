<script setup lang="ts">
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import AuthBrand from '@/components/AuthBrand.vue'
import setupArtwork from '@/assets/img/zongzibay-chan-03.png'
import DownloaderLogo from '@/components/DownloaderLogo.vue'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'
import {
  Loader2,
  Check,
  X,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ShieldCheck,
  User,
  KeyRound,
  Download,
  Server,
  Globe,
  Film,
  Tv,
  Subtitles,
  PlayCircle,
  ArrowRight,
  RefreshCw,
  Eye,
  EyeOff,
  FolderOpen,
  HardDrive,
  ExternalLink,
} from 'lucide-vue-next'
import { toast } from 'vue-sonner'
import { sha256 } from '@/utils/crypto'
import { mergeEnvPlain, parseEnvConfig } from '@/utils/envConfigPrefill'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  getSystemStatusApiV1SystemStatusGet,
  getEnvConfigApiV1SystemEnvConfigGet,
  getExistingConfigApiV1SystemExistingConfigGet,
  testConnectionApiV1SystemTestConnectionPost,
  setupSystemApiV1SystemSetupPost,
  applyDefaultTmdbKeyApiV1SystemConfigApplyDefaultTmdbKeyPost,
  applyDefaultAssrtKeyApiV1SystemConfigApplyDefaultAssrtKeyPost,
} from '@/api/system'

definePageMeta({ layout: false })

const STEPS = [
  { id: 'welcome', label: '欢迎', heading: '欢迎使用粽子湾', icon: PlayCircle },
  { id: 'account', label: '账户', heading: '设置管理员账户', icon: User },
  { id: 'qb', label: '下载器', heading: '连接下载器', icon: Download },
  { id: 'api', label: 'API 密钥', heading: '配置服务密钥', icon: KeyRound },
  { id: 'paths', label: '目录', heading: '设置下载与归档目录', icon: FolderOpen },
  { id: 'test', label: '连通性', heading: '检查服务连接', icon: Globe },
  { id: 'finish', label: '完成', heading: '初始化完成', icon: Check },
]

const currentStep = ref(0)
const activeStep = computed(() => STEPS[currentStep.value]!)
const stepMenu = ref<HTMLDetailsElement>()
const stepHeading = ref<HTMLHeadingElement>()
const loading = ref(false)
const checkingStatus = ref(true)
const systemInitialized = ref(false)

const username = ref('')
const password = ref('')
const showPassword = ref(false)
const secretKey = ref('')
const showSecretKey = ref(false)
const qbHost = ref('')
const qbUsername = ref('')
const qbPassword = ref('')
const qbApiKey = ref('')
const showQbPassword = ref(false)
const showQbApiKey = ref(false)
// 下载器后端类型
type DownloaderType = 'qbittorrent' | 'transmission' | 'aria2'
const downloaders: Record<DownloaderType, string> = {
  qbittorrent: 'qBittorrent',
  transmission: 'Transmission',
  aria2: 'Aria2',
}
const downloaderType = ref<DownloaderType>('qbittorrent')
const tmHost = ref('')
const tmUsername = ref('')
const tmPassword = ref('')
const showTmPassword = ref(false)
const aria2Host = ref('')
const aria2Secret = ref('')
const showAria2Secret = ref(false)
const tmdbApiKey = ref('')
const tmdbApiDomain = ref('https://api.themoviedb.org')
const assrtToken = ref('')
const assrtBaseUrl = ref('https://api.assrt.net')
const piratebayUrl = ref('https://apibay.org/q.php')
const animeGardenUrl = ref('https://animes.garden/api/resources')
const showTmdbKey = ref(false)
const showAssrtToken = ref(false)

// 路径配置
const downloadRootPath = ref('')
const targetRootPath = ref('')
const rootPath = ref('')
const defaultDownloadPath = ref('/temp')
const movieDownloadPath = ref('/temp')
const tvDownloadPath = ref('/temp')
const animeDownloadPath = ref('/temp')
const tempDownloadPath = ref('/temp')
const defaultTargetPath = ref('/nas/movies')
const movieTargetPath = ref('/nas/movies')
const tvTargetPath = ref('/nas/tv')
const animeTargetPath = ref('/nas/anime')

const testResults = ref<Record<string, { success: boolean; message: string }>>({})
const testing = ref(false)
const allTestsPassed = ref(false)
const { showZongzibayChan, init: initChan, setShowChan } = useZongzibayChan()

// qBittorrent 独立连通性测试
const testingQb = ref(false)
const qbTestPassed = ref(false)
const qbTestMessage = ref('')

// 标记已有配置的敏感字段（用于显示提示，不预填明文）
const existingFields = reactive({
  password: false,
  qbHost: false,
  qbPassword: false,
  qbApiKey: false,
  tmHost: false,
  tmPassword: false,
  aria2Host: false,
  aria2Secret: false,
  tmdbApiKey: false,
  assrtToken: false,
})

// 默认密钥应用状态
const applyingDefaults = reactive({
  tmdb: false,
  assrt: false,
})
const showDefaultKeyDialog = ref(false)
const showAutoAppliedTmdbDialog = ref(false)
const defaultKeyTarget = ref<'tmdb' | 'assrt'>('tmdb')
const pendingAdvanceAfterTmdbDialog = ref(false)

const confirmApplyDefaultKeys = async () => {
  const target = defaultKeyTarget.value
  if (target === 'tmdb') applyingDefaults.tmdb = true
  else applyingDefaults.assrt = true
  showDefaultKeyDialog.value = false
  try {
    if (target === 'tmdb') {
      await applyDefaultTmdbKeyApiV1SystemConfigApplyDefaultTmdbKeyPost()
      existingFields.tmdbApiKey = true
      toast.success('TMDB 默认密钥已应用')
    } else {
      await applyDefaultAssrtKeyApiV1SystemConfigApplyDefaultAssrtKeyPost()
      existingFields.assrtToken = true
      toast.success('ASSRT 默认令牌已应用')
    }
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

function hasTmdbKeyConfigured() {
  return Boolean(tmdbApiKey.value.trim() || existingFields.tmdbApiKey)
}

async function autoApplyDefaultTmdbKey() {
  applyingDefaults.tmdb = true
  try {
    await applyDefaultTmdbKeyApiV1SystemConfigApplyDefaultTmdbKeyPost()
    existingFields.tmdbApiKey = true
    return true
  } catch (e: any) {
    toast.error(e?.message || '自动应用 TMDB 默认密钥失败')
    return false
  } finally {
    applyingDefaults.tmdb = false
  }
}

function dismissAutoAppliedTmdbDialog() {
  showAutoAppliedTmdbDialog.value = false
  if (pendingAdvanceAfterTmdbDialog.value) {
    pendingAdvanceAfterTmdbDialog.value = false
    if (currentStep.value < STEPS.length - 1) currentStep.value++
  }
}

function onAutoAppliedTmdbDialogOpenChange(open: boolean) {
  if (!open) dismissAutoAppliedTmdbDialog()
}

function resetApiDefaults() {
  tmdbApiDomain.value = 'https://api.themoviedb.org'
  assrtBaseUrl.value = 'https://api.assrt.net'
  piratebayUrl.value = 'https://apibay.org/q.php'
  animeGardenUrl.value = 'https://animes.garden/api/resources'
  toast.success('已恢复为默认值')
}

function generateSecretKey() {
  const chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789'
  let key = ''
  for (let i = 0; i < 32; i++) {
    key += chars.charAt(Math.floor(Math.random() * chars.length))
  }
  secretKey.value = key
  toast.success('JWT 密钥已随机生成')
}

async function checkStatus() {
  checkingStatus.value = true
  try {
    const res = await getSystemStatusApiV1SystemStatusGet({ skipErrorHandler: true })
    if (res.data?.initialized) {
      systemInitialized.value = true
      toast.error('系统已完成初始化，即将跳转登录页...')
      setTimeout(() => navigateTo('/login'), 2000)
    }
  } catch {
    // 未初始化，继续
  } finally {
    checkingStatus.value = false
  }
}

async function loadEnvConfig() {
  try {
    const res = await getEnvConfigApiV1SystemEnvConfigGet({ skipErrorHandler: true })
    const { plain, configured } = parseEnvConfig(res.data?.parsed)

    // 非敏感字段（用户名、地址）：后端返回真值，可直接预填。
    // 注意是「覆盖」而非「为空才填」——本函数在 loadExistingConfig() 之后执行，
    // 那个函数已经用 config.yml 的模板默认值（qbittorrent.host 默认
    // http://localhost:8080）占好了位。带守卫的话环境变量永远填不进去，
    // 容器里就会拿 localhost 去连——那指向 app 自己，不是下载器容器。
    const merged = mergeEnvPlain(
      { username: username.value, qbHost: qbHost.value, qbUsername: qbUsername.value },
      plain,
    )
    username.value = merged.username
    qbHost.value = merged.qbHost
    qbUsername.value = merged.qbUsername

    // 敏感字段（密码、API Key）：后端只返回「已注入」布尔标记，绝不返回明文。
    // 这里只能标记为已配置，让用户留空保持不变；若当作明文填入会得到字面量
    // "true"，提交后成为真实密码/密钥。
    if (configured.password) existingFields.password = true
    if (configured.qbPassword) existingFields.qbPassword = true
    if (configured.qbApiKey) existingFields.qbApiKey = true
    if (configured.tmdbApiKey) existingFields.tmdbApiKey = true
    if (configured.assrtToken) existingFields.assrtToken = true
  } catch {}
}

async function loadExistingConfig() {
  try {
    const res = await getExistingConfigApiV1SystemExistingConfigGet({ skipErrorHandler: true })
    if (!res.data) return
    const d = res.data

    // 安全：只预填用户名，密码标记已配置
    if (d.security?.username && !username.value) username.value = d.security.username
    if (d.security?.password) existingFields.password = true

    // TMDB：API Key 标记已配置，api_domain 预填
    if (d.tmdb?.api_key) existingFields.tmdbApiKey = true
    if (d.tmdb?.api_domain && !tmdbApiDomain.value) tmdbApiDomain.value = d.tmdb.api_domain

    // qBittorrent：host 和 username 非敏感可预填，密码/API Key 标记已配置
    if (d.qbittorrent?.host) existingFields.qbHost = true
    if (d.qbittorrent?.host && !qbHost.value) qbHost.value = d.qbittorrent.host
    if (d.qbittorrent?.username && !qbUsername.value) qbUsername.value = d.qbittorrent.username
    if (d.qbittorrent?.password) existingFields.qbPassword = true
    if (d.qbittorrent?.api_key) existingFields.qbApiKey = true

    // 下载器后端类型
    if (d.downloader?.active) downloaderType.value = d.downloader.active as DownloaderType
    const dl = d.downloader || {}
    const tmDl = dl.transmission || {}
    if (tmDl.host) existingFields.tmHost = true
    if (tmDl.host && !tmHost.value) tmHost.value = tmDl.host
    if (tmDl.username && !tmUsername.value) tmUsername.value = tmDl.username
    if (tmDl.password) existingFields.tmPassword = true
    const ariaDl = dl.aria2 || {}
    if (ariaDl.host) existingFields.aria2Host = true
    if (ariaDl.host && !aria2Host.value) aria2Host.value = ariaDl.host
    if (ariaDl.secret) existingFields.aria2Secret = true

    // ASSRT：Token 标记已配置，base_url 预填
    if (d.subtitle?.assrt?.token) existingFields.assrtToken = true
    if (d.subtitle?.assrt?.base_url && !assrtBaseUrl.value) assrtBaseUrl.value = d.subtitle.assrt.base_url

    // PirateBay / Anime Garden 预填
    if (d.piratebay?.url && !piratebayUrl.value) piratebayUrl.value = d.piratebay.url
    if (d.anime_garden?.url && !animeGardenUrl.value) animeGardenUrl.value = d.anime_garden.url

    // 路径：全部预填
    const p = d.paths || {}
    if (p.download_root_path && !downloadRootPath.value) downloadRootPath.value = p.download_root_path
    if (p.target_root_path && !targetRootPath.value) targetRootPath.value = p.target_root_path
    if (p.root_path && !rootPath.value) rootPath.value = p.root_path
    if (p.default_download_path && !defaultDownloadPath.value) defaultDownloadPath.value = p.default_download_path
    if (p.movie_download_path && !movieDownloadPath.value) movieDownloadPath.value = p.movie_download_path
    if (p.tv_download_path && !tvDownloadPath.value) tvDownloadPath.value = p.tv_download_path
    if (p.anime_download_path && !animeDownloadPath.value) animeDownloadPath.value = p.anime_download_path
    if (p.temp_download_path && !tempDownloadPath.value) tempDownloadPath.value = p.temp_download_path
    if (p.default_target_path && !defaultTargetPath.value) defaultTargetPath.value = p.default_target_path
    if (p.movie_target_path && !movieTargetPath.value) movieTargetPath.value = p.movie_target_path
    if (p.tv_target_path && !tvTargetPath.value) tvTargetPath.value = p.tv_target_path
    if (p.anime_target_path && !animeTargetPath.value) animeTargetPath.value = p.anime_target_path
  } catch {}
}

async function nextStep() {
  // 步骤 1：账号验证
  if (currentStep.value === 1) {
    if (!username.value.trim()) {
      toast.error('请输入用户名')
      return
    }
    if (!password.value.trim() && !existingFields.password) {
      toast.error('请输入登录密码')
      return
    }
    if (!secretKey.value.trim()) {
      toast.error('请设置 JWT 密钥（可点击"随机生成"）')
      return
    }
    if (secretKey.value.trim() === 'CHANGE_THIS_SECRET_KEY') {
      toast.error('请修改 JWT 密钥，不要使用默认值')
      return
    }
    if (secretKey.value.trim().length < 16) {
      toast.error('JWT 密钥长度至少 16 个字符，请重新生成')
      return
    }
  }
  // 步骤 2：qBittorrent 连通性验证
  if (currentStep.value === 2) {
    if (!qbTestPassed.value) {
      toast.error('请先测试 qBittorrent 连通性，通过后再继续')
      return
    }
  }
  // 步骤 3：未配置 TMDB 时强制写入默认密钥并提示
  if (currentStep.value === 3 && !hasTmdbKeyConfigured()) {
    const ok = await autoApplyDefaultTmdbKey()
    if (!ok) return
    pendingAdvanceAfterTmdbDialog.value = true
    showAutoAppliedTmdbDialog.value = true
    return
  }
  // 步骤 5：连通性测试验证
  if (currentStep.value === 5) {
    if (!allTestsPassed.value) {
      toast.error('请先完成连通性测试，全部通过后再继续')
      return
    }
  }
  if (currentStep.value < STEPS.length - 1) currentStep.value++
}

function prevStep() {
  if (currentStep.value > 0) currentStep.value--
}

function goToStep(index: number) {
  if (index >= currentStep.value || currentStep.value === STEPS.length - 1 || loading.value || applyingDefaults.tmdb) return
  // 进入下载器步骤时重置连通性测试结果（用户可能修改了配置）
  if (index === 2) {
    qbTestPassed.value = false
    qbTestMessage.value = ''
  }
  currentStep.value = index
}

watch(currentStep, () => {
  if (stepMenu.value) stepMenu.value.open = false
  window.scrollTo(0, 0)
  stepHeading.value?.focus({ preventScroll: true })
}, { flush: 'post' })

const DOWNLOADER_LABEL: Record<string, string> = {
  qbittorrent: 'qBittorrent',
  transmission: 'Transmission',
  aria2: 'Aria2',
}

function buildDownloaderPayload() {
  return {
    active: downloaderType.value,
    transmission: {
      host: tmHost.value,
      username: tmUsername.value,
      password: tmPassword.value,
    },
    aria2: {
      host: aria2Host.value,
      secret: aria2Secret.value,
    },
  }
}

async function testQbConnection() {
  const label = DOWNLOADER_LABEL[downloaderType.value] || '下载器'
  if (downloaderType.value === 'qbittorrent') {
    if (!qbHost.value.trim() && !existingFields.qbHost) {
      toast.error('请先填写 qBittorrent WebUI 地址')
      return
    }
  } else if (downloaderType.value === 'transmission') {
    if (!tmHost.value.trim() && !existingFields.tmHost) {
      toast.error('请先填写 Transmission RPC 地址')
      return
    }
  } else {
    if (!aria2Host.value.trim() && !existingFields.aria2Host) {
      toast.error('请先填写 Aria2 RPC 地址')
      return
    }
  }
  testingQb.value = true
  qbTestPassed.value = false
  qbTestMessage.value = ''
  try {
    const res = await testConnectionApiV1SystemTestConnectionPost(
      {
        downloader: buildDownloaderPayload(),
        qb_host: qbHost.value,
        qb_username: qbUsername.value,
        qb_password: qbPassword.value,
        qb_api_key: qbApiKey.value,
      },
      { skipErrorHandler: true },
    )
    const result = res.data?.results?.qbittorrent
    if (result?.success) {
      qbTestPassed.value = true
      qbTestMessage.value = result.message
      toast.success(`${label} 连接成功`)
    } else {
      qbTestPassed.value = false
      qbTestMessage.value = result?.message || '连接失败'
      toast.error(result?.message || `${label} 连接失败`)
    }
  } catch (e: any) {
    qbTestPassed.value = false
    qbTestMessage.value = e.message || '测试失败'
    toast.error(e.message || `${label} 连接测试失败`)
  } finally {
    testingQb.value = false
  }
}

async function runTests() {
  testing.value = true
  testResults.value = {}
  allTestsPassed.value = false
  try {
    const res = await testConnectionApiV1SystemTestConnectionPost(
      {
        downloader: buildDownloaderPayload(),
        tmdb_api_key: tmdbApiKey.value,
        qb_host: qbHost.value,
        qb_username: qbUsername.value,
        qb_password: qbPassword.value,
        qb_api_key: qbApiKey.value,
        assrt_token: assrtToken.value,
        assrt_base_url: assrtBaseUrl.value,
      },
      { skipErrorHandler: true },
    )
    if (res.data?.results) {
      testResults.value = res.data.results
      allTestsPassed.value = res.data.all_success || false
    }
  } catch (e: any) {
    toast.error(e.message || '连通性测试失败')
  } finally {
    testing.value = false
  }
}

async function submitSetup() {
  if (!username.value) {
    toast.error('请输入用户名')
    return
  }
  if (!password.value && !existingFields.password) {
    toast.error('请输入登录密码')
    return
  }
  if (!secretKey.value.trim()) {
    toast.error('请设置 JWT 密钥（返回步骤1点击"随机生成"）')
    return
  }
  if (secretKey.value.trim() === 'CHANGE_THIS_SECRET_KEY') {
    toast.error('请修改 JWT 密钥，不要使用默认值')
    return
  }
  if (secretKey.value.trim().length < 16) {
    toast.error('JWT 密钥长度至少 16 个字符，请返回步骤1重新生成')
    return
  }
  loading.value = true
  try {
    await setupSystemApiV1SystemSetupPost(
      {
        username: username.value,
        password: password.value ? await sha256(password.value) : '',
        secret_key: secretKey.value,
        downloader: buildDownloaderPayload(),
        qb_host: qbHost.value,
        qb_username: qbUsername.value,
        qb_password: qbPassword.value,
        qb_api_key: qbApiKey.value,
        tmdb_api_key: tmdbApiKey.value,
        tmdb_api_domain: tmdbApiDomain.value,
        assrt_token: assrtToken.value,
        assrt_base_url: assrtBaseUrl.value,
        piratebay_url: piratebayUrl.value,
        anime_garden_url: animeGardenUrl.value,
        download_root_path: downloadRootPath.value,
        target_root_path: targetRootPath.value,
        root_path: rootPath.value,
        default_download_path: defaultDownloadPath.value,
        movie_download_path: movieDownloadPath.value,
        tv_download_path: tvDownloadPath.value,
        anime_download_path: animeDownloadPath.value,
        temp_download_path: tempDownloadPath.value,
        default_target_path: defaultTargetPath.value,
        movie_target_path: movieTargetPath.value,
        tv_target_path: tvTargetPath.value,
        anime_target_path: animeTargetPath.value,
      },
      { skipErrorHandler: true },
    )
    toast.success('初始化完成！')
    currentStep.value = STEPS.length - 1
  } catch (e: any) {
    toast.error(e.message || '初始化失败')
  } finally {
    loading.value = false
  }
}

const testServices = [
  { key: 'tmdb', label: 'TMDB', icon: Film },
  { key: 'piratebay', label: '海盗湾 (PirateBay)', icon: Globe },
  { key: 'anime_garden', label: '动漫花园 (Anime Garden)', icon: Tv },
  { key: 'assrt', label: 'ASSRT 字幕', icon: Subtitles },
  { key: 'qbittorrent', label: 'qBittorrent', icon: Download },
]

onMounted(async () => {
  initChan()
  await checkStatus()
  if (!systemInitialized.value) {
    await loadExistingConfig()  // 从已有 YAML 配置文件预填
    await loadEnvConfig()       // 从 Docker 环境变量补充覆盖
  }
})
</script>

<template>
  <div class="setup-page bg-background">
    <div v-if="checkingStatus" class="setup-status">
      <Loader2 class="w-8 h-8 animate-spin text-primary" />
      <p class="text-muted-foreground">正在检查系统状态...</p>
    </div>

    <div v-else-if="systemInitialized" class="setup-status">
      <div class="status-icon">
        <Check class="w-6 h-6" />
      </div>
      <h1 class="text-2xl font-bold">系统已完成初始化</h1>
      <p class="text-muted-foreground">即将跳转到登录页面...</p>
    </div>

    <div v-else class="setup-workspace">
      <AuthBrand compact :artwork="showZongzibayChan ? setupArtwork : undefined">
        <nav class="setup-steps" aria-label="初始化步骤">
          <button
            v-for="(step, idx) in STEPS"
            :key="step.id"
            type="button"
            class="setup-step"
            :disabled="idx >= currentStep || currentStep === STEPS.length - 1 || loading || applyingDefaults.tmdb"
            :aria-current="idx === currentStep ? 'step' : undefined"
            @click="goToStep(idx)"
          >
            <component :is="step.icon" class="size-4 shrink-0" aria-hidden="true" />
            <span>{{ step.label }}</span>
            <Check v-if="idx < currentStep" class="ms-auto size-4" aria-hidden="true" />
          </button>
        </nav>
      </AuthBrand>

      <main class="setup-main">
        <header class="setup-header">
          <div class="setup-progress-label">
            <p class="text-sm font-medium text-muted-foreground">初始化</p>
            <span class="text-sm font-medium tabular-nums text-muted-foreground">{{ currentStep + 1 }} / {{ STEPS.length }}</span>
          </div>
          <details ref="stepMenu" class="setup-step-menu">
            <summary>
              <component :is="activeStep.icon" class="size-4 text-primary" aria-hidden="true" />
              <span>{{ activeStep.label }}</span>
              <span class="ms-auto tabular-nums text-muted-foreground">{{ currentStep + 1 }} / {{ STEPS.length }}</span>
              <ChevronDown class="setup-menu-arrow size-4 text-muted-foreground" aria-hidden="true" />
            </summary>
            <nav class="setup-menu-options" aria-label="初始化步骤">
              <Button
                v-for="(step, idx) in STEPS"
                :key="step.id"
                variant="outline"
                class="h-11 justify-start"
                :disabled="idx >= currentStep || currentStep === STEPS.length - 1 || loading || applyingDefaults.tmdb"
                :aria-current="idx === currentStep ? 'step' : undefined"
                @click="goToStep(idx)"
              >
                <component :is="step.icon" aria-hidden="true" />{{ step.label }}
              </Button>
            </nav>
          </details>
          <div class="setup-progress" role="progressbar" aria-label="初始化进度" :aria-valuenow="currentStep + 1" :aria-valuemax="STEPS.length" :aria-valuemin="1">
            <span v-for="(step, idx) in STEPS" :key="step.id" :class="{ 'is-filled': idx <= currentStep }" />
          </div>
        </header>
      <div :key="currentStep" class="setup-content">
        <h1 ref="stepHeading" class="setup-heading" tabindex="-1">{{ activeStep.heading }}</h1>
        <!-- 欢迎 -->
        <div v-if="currentStep === 0" class="setup-welcome">
          <p class="leading-relaxed text-muted-foreground">准备好管理员账户、下载器地址和归档目录，即可开始配置。</p>
          <div class="setup-downloaders" aria-label="支持的下载器">
            <span v-for="(label, type) in downloaders" :key="type">
              <DownloaderLogo :downloader="type" class="size-6" />{{ label }}
            </span>
          </div>
          <Button class="setup-primary setup-welcome-button h-11" @click="nextStep">
            开始配置 <ArrowRight class="size-4" />
          </Button>
        </div>

        <!-- 账户 -->
        <div v-if="currentStep === 1" class="space-y-4">
          <div class="space-y-1.5">
            <Label for="su" class="text-sm font-medium text-foreground/75">用户名 <span class="text-red-500">*</span></Label>
            <div class="input-wrapper">
              <User class="input-icon" />
              <Input control-size="lg" id="su" v-model="username" placeholder="设置管理员用户名" autocomplete="username" class="input-field" aria-required="true" />
            </div>
          </div>
          <div class="space-y-1.5">
            <Label for="sp" class="text-sm font-medium text-foreground/75">登录密码 <span class="text-red-500">*</span></Label>
            <div class="input-wrapper">
              <KeyRound class="input-icon" />
              <Input control-size="lg" id="sp" v-model="password" :type="showPassword ? 'text' : 'password'" :placeholder="existingFields.password ? '已配置，留空则保持不变' : '设置管理员密码'" autocomplete="new-password" class="input-field" :aria-required="!existingFields.password" />
              <button type="button" class="password-toggle" :aria-label="showPassword ? '隐藏密码' : '显示密码'" @click="showPassword = !showPassword">
                <Eye v-if="!showPassword" class="w-4 h-4" />
                <EyeOff v-else class="w-4 h-4" />
              </button>
            </div>
          </div>
          <div class="space-y-1.5">
            <Label for="sk" class="text-sm font-medium text-foreground/75">JWT 密钥 <span class="text-red-500">*</span></Label>
            <div class="flex gap-2">
              <div class="input-wrapper flex-1">
                <ShieldCheck class="input-icon" />
                <Input control-size="lg" id="sk" v-model="secretKey" :type="showSecretKey ? 'text' : 'password'" placeholder="至少 16 个字符" autocomplete="off" class="input-field" aria-required="true" />
                <button type="button" class="password-toggle" :aria-label="showSecretKey ? '隐藏密钥' : '显示密钥'" @click="showSecretKey = !showSecretKey">
                  <Eye v-if="!showSecretKey" class="w-4 h-4" />
                  <EyeOff v-else class="w-4 h-4" />
                </button>
              </div>
              <Button
                size="lg"
                variant="outline"
                class="h-11 shrink-0"
                @click="generateSecretKey"
              >
                <RefreshCw class="size-4" />
                随机生成
              </Button>
            </div>
          </div>
          <label class="flex min-h-11 cursor-pointer items-center justify-between border-t border-border pt-2 text-sm font-medium">
            显示粽子娘
            <button
              type="button"
              role="switch"
              aria-label="显示粽子娘"
              :aria-checked="showZongzibayChan"
              class="setup-toggle"
              @click="setShowChan(!showZongzibayChan)"
            >
              <span />
            </button>
          </label>
        </div>

        <!-- 下载器后端 -->
        <div v-if="currentStep === 2" class="space-y-4">
          <!-- 后端类型选择 -->
          <div class="space-y-1.5">
            <Label id="setup-downloader-label">下载器类型 <span class="text-destructive">*</span></Label>
            <RadioGroup v-model="downloaderType" aria-labelledby="setup-downloader-label" class="grid-cols-1 gap-2 sm:grid-cols-3">
              <RadioGroupItem v-for="(label, type) in downloaders" :key="type" :value="type" variant="card">
                <DownloaderLogo :downloader="type" />
                <span class="min-w-0 truncate">{{ label }}</span>
              </RadioGroupItem>
            </RadioGroup>
          </div>

          <!-- qBittorrent 表单 -->
          <template v-if="downloaderType === 'qbittorrent'">
            <div class="space-y-1.5">
              <Label for="qb-host" class="text-sm font-medium text-foreground/75">WebUI 地址 <span class="text-red-500">*</span></Label>
              <div class="input-wrapper">
                <Server class="input-icon" />
                <Input control-size="lg" id="qb-host" v-model="qbHost" placeholder="http://localhost:8080" class="input-field" />
              </div>
            </div>
            <div class="space-y-1.5">
              <Label class="text-sm font-medium text-foreground/75">用户名与密码</Label>
              <div class="grid grid-cols-2 gap-2">
                <Input control-size="lg" v-model="qbUsername" aria-label="qBittorrent 用户名" placeholder="用户名" class="input-field !pl-3" />
                <div class="input-wrapper">
                  <Input control-size="lg" v-model="qbPassword" aria-label="qBittorrent 密码" :type="showQbPassword ? 'text' : 'password'" :placeholder="existingFields.qbPassword ? '已配置，留空则保持不变' : '密码'" class="input-field !pl-3" />
                  <button type="button" class="password-toggle" :aria-label="showQbPassword ? '隐藏密码' : '显示密码'" @click="showQbPassword = !showQbPassword">
                    <Eye v-if="!showQbPassword" class="w-4 h-4" />
                    <EyeOff v-else class="w-4 h-4" />
                  </button>
                </div>
              </div>
            </div>
            <div class="flex items-center gap-3">
              <div class="flex-1 h-px bg-border" />
              <span class="text-xs text-muted-foreground shrink-0">或</span>
              <div class="flex-1 h-px bg-border" />
            </div>
            <div class="space-y-1.5">
              <Label for="qb-api" class="text-sm font-medium text-foreground/75">API Key <span class="text-xs text-muted-foreground">(qB 5.2.0+)</span></Label>
              <div class="input-wrapper">
                <KeyRound class="input-icon" />
                <Input control-size="lg" id="qb-api" v-model="qbApiKey" :type="showQbApiKey ? 'text' : 'password'" :placeholder="existingFields.qbApiKey ? '已配置，留空则保持不变' : 'qBittorrent API Key'" class="input-field" />
                <button type="button" class="password-toggle" :aria-label="showQbApiKey ? '隐藏 API Key' : '显示 API Key'" @click="showQbApiKey = !showQbApiKey">
                  <Eye v-if="!showQbApiKey" class="w-4 h-4" />
                  <EyeOff v-else class="w-4 h-4" />
                </button>
              </div>
            </div>
          </template>

          <!-- Transmission 表单 -->
          <template v-else-if="downloaderType === 'transmission'">
            <div class="space-y-1.5">
              <Label for="tm-host" class="text-sm font-medium text-foreground/75">RPC 地址 <span class="text-red-500">*</span></Label>
              <div class="input-wrapper">
                <Server class="input-icon" />
                <Input control-size="lg" id="tm-host" v-model="tmHost" placeholder="http://localhost:9091" class="input-field" />
              </div>
            </div>
            <div class="grid grid-cols-2 gap-2">
              <Input control-size="lg" v-model="tmUsername" placeholder="用户名（可选）" class="input-field !pl-3" />
              <div class="input-wrapper">
                <Input control-size="lg" v-model="tmPassword" :type="showTmPassword ? 'text' : 'password'" :placeholder="existingFields.tmPassword ? '已配置，留空则保持不变' : '密码（可选）'" class="input-field !pl-3" />
                <button type="button" class="password-toggle" :aria-label="showTmPassword ? '隐藏密码' : '显示密码'" @click="showTmPassword = !showTmPassword">
                  <Eye v-if="!showTmPassword" class="w-4 h-4" />
                  <EyeOff v-else class="w-4 h-4" />
                </button>
              </div>
            </div>
          </template>

          <!-- Aria2 表单 -->
          <template v-else-if="downloaderType === 'aria2'">
            <div class="space-y-1.5">
              <Label for="aria-host" class="text-sm font-medium text-foreground/75">RPC 地址 <span class="text-red-500">*</span></Label>
              <div class="input-wrapper">
                <Server class="input-icon" />
                <Input control-size="lg" id="aria-host" v-model="aria2Host" placeholder="http://localhost:6800" class="input-field" />
              </div>
            </div>
            <div class="space-y-1.5">
              <Label for="aria-secret" class="text-sm font-medium text-foreground/75">RPC Secret <span class="text-xs text-muted-foreground/60">(rpc-secret，可选)</span></Label>
              <div class="input-wrapper">
                <KeyRound class="input-icon" />
                <Input control-size="lg" id="aria-secret" v-model="aria2Secret" :type="showAria2Secret ? 'text' : 'password'" :placeholder="existingFields.aria2Secret ? '已配置，留空则保持不变' : 'rpc-secret'" class="input-field" />
                <button type="button" class="password-toggle" :aria-label="showAria2Secret ? '隐藏 RPC Secret' : '显示 RPC Secret'" @click="showAria2Secret = !showAria2Secret">
                  <Eye v-if="!showAria2Secret" class="w-4 h-4" />
                  <EyeOff v-else class="w-4 h-4" />
                </button>
              </div>
            </div>
            <p class="text-xs text-muted-foreground/60">注意：Aria2 不支持种子内重命名与移动归档，将降级为复制模式</p>
          </template>

          <!-- 连通性测试 -->
          <div class="pt-2 border-t border-border/50">
            <div class="flex items-center gap-2">
              <Button variant="outline" class="h-11" :disabled="testingQb" @click="testQbConnection">
                <Loader2 v-if="testingQb" class="w-4 h-4 mr-1.5 animate-spin" />
                <RefreshCw v-else class="w-4 h-4 mr-1.5" />
                {{ testingQb ? '测试中…' : '测试连接' }}
              </Button>
              <div v-if="qbTestPassed" class="flex items-center gap-1.5 text-green-600 text-sm">
                <Check class="w-4 h-4" />
                <span>连接成功</span>
              </div>
              <div v-else-if="qbTestMessage && !testingQb" class="flex items-center gap-1.5 text-red-500 text-sm">
                <X class="w-4 h-4" />
                <span class="truncate max-w-[200px]">{{ qbTestMessage }}</span>
              </div>
            </div>
          </div>
        </div>

        <!-- API Keys -->
        <div v-if="currentStep === 3" class="setup-api space-y-4">
          <!-- TMDB -->
          <div class="space-y-3 border border-border/60 rounded-lg p-4">
            <div class="flex items-center justify-between">
              <div class="flex items-center gap-2">
                <Film class="h-4 w-4 text-muted-foreground" />
                <span class="text-sm font-medium text-foreground/75">TMDB <span class="text-red-500">*</span></span>
              </div>
              <a href="https://github.com/PolarWS/ZongziBay/blob/main/docs/api_keys_guide.md" target="_blank" class="flex items-center gap-1 text-xs text-primary hover:underline shrink-0">
                获取教程 <ExternalLink class="w-3 h-3" />
              </a>
            </div>
            <p class="text-sm text-muted-foreground">用于影视搜索和识别。留空时使用项目默认密钥。</p>
            <div class="space-y-1.5">
              <Label for="setup-tmdb-key">API Key</Label>
              <div class="flex gap-2">
                <div class="input-wrapper flex-1">
                  <Input id="setup-tmdb-key" v-model="tmdbApiKey" :type="showTmdbKey ? 'text' : 'password'" :placeholder="existingFields.tmdbApiKey ? '已配置，留空则保持不变' : '从 tmdb.org 获取'" class="input-field !pl-3" />
                  <button type="button" class="password-toggle" :aria-label="showTmdbKey ? '隐藏 TMDB 密钥' : '显示 TMDB 密钥'" @click="showTmdbKey = !showTmdbKey">
                    <Eye v-if="!showTmdbKey" class="w-3.5 h-3.5" />
                    <EyeOff v-else class="w-3.5 h-3.5" />
                  </button>
                </div>
                <Button size="lg" variant="outline" class="h-11 shrink-0" :disabled="applyingDefaults.tmdb || applyingDefaults.assrt" @click="applyDefaultTmdbKey">
                  {{ applyingDefaults.tmdb ? '应用中…' : '使用默认' }}
                </Button>
              </div>
            </div>
          </div>

          <!-- ASSRT -->
          <div class="space-y-3 border border-border/60 rounded-lg p-4">
            <div class="flex items-center justify-between">
              <div class="flex items-center gap-2">
                <Subtitles class="h-4 w-4 text-muted-foreground" />
                <span class="text-sm font-medium text-foreground/75">ASSRT 字幕</span>
              </div>
              <a href="https://github.com/PolarWS/ZongziBay/blob/main/docs/api_keys_guide.md" target="_blank" class="flex items-center gap-1 text-xs text-primary hover:underline shrink-0">
                获取教程 <ExternalLink class="w-3 h-3" />
              </a>
            </div>
            <div class="space-y-1.5">
              <Label for="setup-assrt-token">Token</Label>
              <div class="flex gap-2">
                <div class="input-wrapper flex-1">
                  <Input id="setup-assrt-token" v-model="assrtToken" :type="showAssrtToken ? 'text' : 'password'" :placeholder="existingFields.assrtToken ? '已配置，留空则保持不变' : '从 assrt.net 获取'" class="input-field !pl-3" />
                  <button type="button" class="password-toggle" :aria-label="showAssrtToken ? '隐藏 ASSRT 令牌' : '显示 ASSRT 令牌'" @click="showAssrtToken = !showAssrtToken">
                    <Eye v-if="!showAssrtToken" class="w-3.5 h-3.5" />
                    <EyeOff v-else class="w-3.5 h-3.5" />
                  </button>
                </div>
                <Button size="lg" variant="outline" class="h-11 shrink-0" :disabled="applyingDefaults.assrt || applyingDefaults.tmdb" @click="applyDefaultAssrtKey">
                  {{ applyingDefaults.assrt ? '应用中…' : '使用默认' }}
                </Button>
              </div>
            </div>
          </div>

          <details class="setup-endpoints">
            <summary>
              <Server class="size-4 text-primary" aria-hidden="true" />
              <span>服务地址</span>
              <ChevronDown class="setup-menu-arrow ms-auto size-4 text-muted-foreground" aria-hidden="true" />
            </summary>
            <div class="grid gap-3 p-4 sm:grid-cols-2">
              <div class="space-y-1">
                <Label for="setup-tmdb-domain">TMDB</Label>
                <Input id="setup-tmdb-domain" v-model="tmdbApiDomain" />
              </div>
              <div class="space-y-1">
                <Label for="setup-assrt-url">ASSRT 字幕</Label>
                <Input id="setup-assrt-url" v-model="assrtBaseUrl" />
              </div>
              <div class="space-y-1">
                <Label for="setup-piratebay-url">海盗湾</Label>
                <Input id="setup-piratebay-url" v-model="piratebayUrl" />
              </div>
              <div class="space-y-1">
                <Label for="setup-anime-url">动漫花园</Label>
                <Input id="setup-anime-url" v-model="animeGardenUrl" />
              </div>
              <Button variant="outline" class="h-11 justify-self-start" @click="resetApiDefaults">
                <RefreshCw class="size-4" aria-hidden="true" />恢复默认
              </Button>
            </div>
          </details>
        </div>

        <!-- 项目目录 -->
        <div v-if="currentStep === 4" class="space-y-5">
          <p class="text-xs text-muted-foreground">配置文件的下载保存路径与刮削归档路径，通常保持默认即可使用</p>

          <!-- 根路径 -->
          <div class="space-y-3 border border-border/60 rounded-lg p-4">
            <div class="flex items-center gap-2">
              <HardDrive class="h-4 w-4 text-muted-foreground" />
              <span class="text-sm font-medium text-foreground/75">根路径</span>
            </div>
            <p class="text-xs text-muted-foreground/60">
              用于补全路径前缀，如 qBittorrent 挂载 /video 但本项目挂载 D:/docker/video，则填 D:/docker；一致则留空
            </p>
            <div class="grid gap-3 sm:grid-cols-2">
              <div class="space-y-1 sm:col-span-2">
                <Label class="text-xs">下载根路径</Label>
                <Input control-size="lg" v-model="downloadRootPath" placeholder="留空即不补全前缀" class="input-field !pl-3 !text-xs" />
              </div>
              <div class="space-y-1 sm:col-span-2">
                <Label class="text-xs">归档根路径</Label>
                <Input control-size="lg" v-model="targetRootPath" placeholder="留空即不补全前缀" class="input-field !pl-3 !text-xs" />
              </div>
              <div class="space-y-1 sm:col-span-2">
                <Label class="text-xs">回退根路径</Label>
                <Input control-size="lg" v-model="rootPath" placeholder="未配上面两个时回退用" class="input-field !pl-3 !text-xs" />
              </div>
            </div>
          </div>

          <!-- 下载路径 -->
          <div class="space-y-3 border border-border/60 rounded-lg p-4">
            <div class="flex items-center gap-2">
              <Download class="h-4 w-4 text-muted-foreground" />
              <span class="text-sm font-medium text-foreground/75">下载路径</span>
            </div>
            <p class="text-xs text-muted-foreground/60">qBittorrent 下载时的保存位置，各分类可独立配置</p>
            <div class="grid gap-3 sm:grid-cols-2">
              <div class="space-y-1">
                <Label class="text-xs">默认</Label>
                <Input control-size="lg" v-model="defaultDownloadPath" class="input-field !pl-3 !text-xs" />
              </div>
              <div class="space-y-1">
                <Label class="text-xs">电影</Label>
                <Input control-size="lg" v-model="movieDownloadPath" class="input-field !pl-3 !text-xs" />
              </div>
              <div class="space-y-1">
                <Label class="text-xs">剧集</Label>
                <Input control-size="lg" v-model="tvDownloadPath" class="input-field !pl-3 !text-xs" />
              </div>
              <div class="space-y-1">
                <Label class="text-xs">番剧</Label>
                <Input control-size="lg" v-model="animeDownloadPath" class="input-field !pl-3 !text-xs" />
              </div>
              <div class="space-y-1 sm:col-span-2">
                <Label class="text-xs">临时</Label>
                <Input control-size="lg" v-model="tempDownloadPath" class="input-field !pl-3 !text-xs" />
              </div>
            </div>
          </div>

          <!-- 归档路径 -->
          <div class="space-y-3 border border-border/60 rounded-lg p-4">
            <div class="flex items-center gap-2">
              <FolderOpen class="h-4 w-4 text-muted-foreground" />
              <span class="text-sm font-medium text-foreground/75">归档路径</span>
            </div>
            <p class="text-xs text-muted-foreground/60">整理刮削后的最终存储位置，各分类可独立配置</p>
            <div class="grid gap-3 sm:grid-cols-2">
              <div class="space-y-1">
                <Label class="text-xs">默认</Label>
                <Input control-size="lg" v-model="defaultTargetPath" class="input-field !pl-3 !text-xs" />
              </div>
              <div class="space-y-1">
                <Label class="text-xs">电影</Label>
                <Input control-size="lg" v-model="movieTargetPath" class="input-field !pl-3 !text-xs" />
              </div>
              <div class="space-y-1">
                <Label class="text-xs">剧集</Label>
                <Input control-size="lg" v-model="tvTargetPath" class="input-field !pl-3 !text-xs" />
              </div>
              <div class="space-y-1">
                <Label class="text-xs">番剧</Label>
                <Input control-size="lg" v-model="animeTargetPath" class="input-field !pl-3 !text-xs" />
              </div>
            </div>
          </div>
        </div>

        <!-- 连通性测试 -->
        <div v-if="currentStep === 5" class="space-y-4">
          <p class="text-sm text-muted-foreground">测试各项服务的连接状态，建议全部通过后再完成初始化</p>
          <div class="space-y-2">
            <div
              v-for="svc in testServices"
              :key="svc.key"
              class="test-item"
              :class="{ success: testResults[svc.key]?.success, fail: testResults[svc.key] && !testResults[svc.key].success }"
            >
              <div class="flex items-center gap-3">
                <component :is="svc.icon" class="w-4 h-4 shrink-0" />
                <span class="text-sm font-medium">{{ svc.label }}</span>
              </div>
              <div class="flex items-center gap-2">
                <span v-if="!testResults[svc.key] && !testing" class="text-xs text-muted-foreground/50">等待测试</span>
                <span v-else-if="!testResults[svc.key] && testing" class="text-xs text-muted-foreground">测试中...</span>
                <template v-else>
                  <Check v-if="testResults[svc.key]?.success" class="w-4 h-4 text-green-500" />
                  <X v-else class="w-4 h-4 text-red-500" />
                  <span class="text-xs" :class="testResults[svc.key]?.success ? 'text-green-600' : 'text-red-600'">
                    {{ testResults[svc.key]?.message }}
                  </span>
                </template>
              </div>
            </div>
          </div>
          <Button class="setup-primary h-11" :disabled="testing" @click="runTests">
            <Loader2 v-if="testing" class="w-4 h-4 mr-2 animate-spin" />
            <RefreshCw v-else class="w-4 h-4 mr-2" />
            {{ testing ? '测试中...' : '开始测试' }}
          </Button>
          <p v-if="allTestsPassed" class="text-center text-sm text-green-600 font-medium">全部服务连通性正常，可以继续完成初始化</p>
        </div>

        <!-- 完成 -->
        <div v-if="currentStep === 6" class="space-y-5">
          <div class="finish-icon-wrapper">
            <Check class="w-10 h-10 text-green-500" />
          </div>
          <p class="text-sm leading-relaxed text-muted-foreground">请使用刚设置的管理员账户登录。</p>
          <Button class="setup-primary h-11" @click="navigateTo('/login')">
            前往登录 <ArrowRight class="w-4 h-4 ml-1.5" />
          </Button>
        </div>
      </div>

      <div v-if="currentStep > 0 && currentStep < 6" class="mt-6 flex items-center justify-between gap-3 border-t border-border pt-4">
        <Button variant="outline" class="h-11" :disabled="loading || applyingDefaults.tmdb" @click="prevStep"><ChevronLeft class="w-4 h-4 mr-1" />上一步</Button>
        <Button v-if="currentStep === 5" class="setup-primary h-11" :disabled="loading" @click="submitSetup">
          <Loader2 v-if="loading" class="w-4 h-4 mr-1.5 animate-spin" />
          {{ loading ? '初始化中...' : '完成初始化' }}
        </Button>
        <Button v-else-if="currentStep < 5" class="setup-primary h-11" :disabled="applyingDefaults.tmdb" @click="nextStep">
          <Loader2 v-if="applyingDefaults.tmdb && currentStep === 3" class="w-4 h-4 mr-1.5 animate-spin" />
          {{ applyingDefaults.tmdb && currentStep === 3 ? '配置中…' : '下一步' }}
          <ChevronRight v-if="!(applyingDefaults.tmdb && currentStep === 3)" class="w-4 h-4 ml-1" />
        </Button>
      </div>

      </main>
    </div>

    <!-- 默认密钥确认对话框 -->
    <Dialog v-model:open="showDefaultKeyDialog">
      <DialogContent class="max-w-md w-[calc(100vw-1rem)] sm:w-full">
        <DialogHeader>
          <DialogTitle>使用项目默认密钥</DialogTitle>
          <DialogDescription class="space-y-3 text-left">
            <p v-if="defaultKeyTarget === 'tmdb'">
              TMDB API Key 用于影视搜索与元数据识别，<strong class="text-foreground">未配置将无法使用基础服务</strong>。
            </p>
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

    <!-- 未填写 TMDB 时自动应用默认密钥的提示 -->
    <Dialog :open="showAutoAppliedTmdbDialog" @update:open="onAutoAppliedTmdbDialogOpenChange">
      <DialogContent class="max-w-md w-[calc(100vw-1rem)] sm:w-full">
        <DialogHeader>
          <DialogTitle>已自动配置 TMDB 默认密钥</DialogTitle>
          <DialogDescription class="space-y-3 text-left">
            <p>
              TMDB API Key 用于影视搜索与元数据识别，<strong class="text-foreground">没有它将无法使用基础服务</strong>。
              检测到你尚未填写，已为你<strong class="text-foreground">自动写入项目默认密钥</strong>，以便继续初始化。
            </p>
            <p>
              该密钥为公共密钥，<strong class="text-foreground">请求速率有严格限制</strong>，多人共用时可能触发限流导致元数据获取失败。
              建议稍后前往官网<strong class="text-foreground">免费申请自己的密钥</strong>：
            </p>
            <ul class="list-disc list-inside space-y-1 text-xs">
              <li>TMDB：<a href="https://www.themoviedb.org/settings/api" target="_blank" rel="noopener noreferrer" class="text-primary underline">themoviedb.org/settings/api</a></li>
            </ul>
            <p class="text-xs">
              详细图文教程：<a href="https://github.com/PolarWS/ZongziBay/blob/main/docs/api_keys_guide.md" target="_blank" rel="noopener noreferrer" class="text-primary underline">API Key 获取指南</a>
            </p>
          </DialogDescription>
        </DialogHeader>
        <div class="flex justify-end mt-4">
          <Button @click="dismissAutoAppliedTmdbDialog">知道了，继续</Button>
        </div>
      </DialogContent>
    </Dialog>
  </div>
</template>

<style scoped>
.setup-page {
  min-height: 100svh;
  color: var(--foreground);
  --setup-ink: color-mix(in oklab, var(--primary) 22%, black);
  --setup-selected: color-mix(in oklab, var(--primary) 58%, var(--foreground));
}
.setup-status {
  display: grid;
  min-height: 100svh;
  place-content: center;
  justify-items: center;
  gap: 1rem;
  padding: 1.5rem;
  text-align: center;
}
.status-icon, .finish-icon-wrapper {
  display: inline-grid;
  place-items: center;
  width: 3.5rem;
  height: 3.5rem;
  color: var(--primary);
  background: color-mix(in oklab, var(--primary) 12%, var(--background));
  border-radius: var(--radius);
}
.setup-workspace {
  min-height: 100svh;
}
.setup-main {
  width: min(100%, 52rem);
  min-width: 0;
  margin-inline: auto;
  padding: 1.25rem clamp(1.125rem, 5vw, 4.5rem) 3rem;
}
.setup-progress-label, .setup-steps {
  display: none;
}
.setup-step-menu summary,
.setup-endpoints summary {
  display: flex;
  min-height: 2.75rem;
  align-items: center;
  gap: .625rem;
  padding-inline: .75rem;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  list-style: none;
  cursor: pointer;
  font-size: .875rem;
  font-weight: 600;
}
.setup-step-menu summary::-webkit-details-marker,
.setup-endpoints summary::-webkit-details-marker { display: none; }
.setup-step-menu summary:hover,
.setup-endpoints summary:hover { border-color: var(--ring); }
.setup-step-menu summary:focus-visible,
.setup-endpoints summary:focus-visible,
.password-toggle:focus-visible,
.setup-toggle:focus-visible {
  outline: 2px solid var(--ring);
  outline-offset: 2px;
}
.setup-step-menu[open] .setup-menu-arrow,
.setup-endpoints[open] .setup-menu-arrow { rotate: 180deg; }
.setup-menu-options {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: .375rem;
  margin-top: .5rem;
}
.setup-menu-options [aria-current='step'] {
  opacity: 1;
  border-color: var(--primary);
  background: color-mix(in oklab, var(--primary) 12%, var(--background));
}
.setup-menu-options [aria-current='step'] { color: var(--setup-selected); }
.setup-content :deep([data-slot='radio-group-item'][data-state='checked']) { color: var(--setup-selected); }
.setup-api a { color: var(--setup-selected); }
.setup-progress {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: 1fr;
  gap: .375rem;
  margin-top: .75rem;
}
.setup-progress span {
  height: .25rem;
  border-radius: 1rem;
  background: var(--input);
  transition: background-color 250ms ease;
}
.setup-progress .is-filled { background: var(--primary); }
.setup-content {
  margin-top: clamp(1.75rem, 6vw, 4.5rem);
  animation: setup-step-enter 320ms ease-out both;
}
.setup-heading {
  margin-bottom: 1.5rem;
  font-size: clamp(1.75rem, 4.5vw, 3.5rem);
  font-weight: 700;
  letter-spacing: -.045em;
  line-height: 1.1;
  overflow-wrap: anywhere;
}
.setup-heading:focus { outline: none; }
.setup-welcome {
  display: grid;
  justify-items: start;
  gap: 1.75rem;
}
.setup-downloaders {
  display: grid;
  width: 100%;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  border-block: 1px solid var(--border);
}
.setup-downloaders > span {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: .625rem;
  padding: .875rem .125rem;
  font-size: clamp(.75rem, 2.8vw, .875rem);
  font-weight: 600;
}
.setup-downloaders > span + span { border-inline-start: 1px solid var(--border); }
.setup-primary {
  font-weight: 600;
}
.setup-welcome-button {
  width: 100%;
  justify-content: space-between;
}
.setup-toggle {
  display: grid;
  width: 3rem;
  min-height: 2.75rem;
  place-items: center;
  cursor: pointer;
}
.setup-toggle span {
  display: flex;
  width: 2.75rem;
  padding: .125rem;
  border-radius: 1rem;
  background: var(--muted-foreground);
  transition: background-color 150ms ease;
}
.setup-toggle span::after {
  content: '';
  width: 1.25rem;
  height: 1.25rem;
  border-radius: 50%;
  background: var(--primary-foreground);
  transition: transform 150ms ease;
}
.setup-toggle[aria-checked='true'] span { background: var(--primary); }
.setup-toggle[aria-checked='true'] span::after { transform: translateX(1.25rem); }
@media (min-width: 640px) {
  .setup-downloaders > span { flex-direction: row; padding-block: 1.125rem; }
  .setup-welcome-button { width: 11rem; }
}
@media (min-width: 1024px) {
  .setup-workspace {
    display: grid;
    grid-template-columns: minmax(18rem, 28vw) minmax(0, 1fr);
  }
  .setup-workspace > :first-child {
    position: sticky;
    top: 0;
    min-height: 100svh;
    align-self: start;
  }
  .setup-main { padding-top: clamp(2rem, 6vh, 4.5rem); }
  .setup-content:has(.setup-welcome) { margin-top: clamp(4.5rem, 14vh, 10rem); }
  .setup-progress-label { display: flex; justify-content: space-between; gap: 1rem; }
  .setup-step-menu { display: none; }
  .setup-steps { display: grid; gap: .25rem; position: relative; z-index: 2; }
  .setup-step {
    display: flex;
    min-height: 2.75rem;
    align-items: center;
    gap: .875rem;
    padding-inline: .875rem;
    border: 1px solid transparent;
    border-radius: var(--radius);
    color: var(--setup-ink);
    font-size: .875rem;
    text-align: start;
  }
  .setup-step:enabled { cursor: pointer; }
  .setup-step:enabled:hover { background: #fff5; }
  .setup-step:focus-visible { outline: 2px solid var(--setup-ink); }
  .setup-step[aria-current='step'] {
    border-color: #fff9;
    background: var(--primary-foreground);
    color: color-mix(in oklab, var(--primary) 56%, black);
    font-weight: 700;
  }
}
.input-wrapper { position: relative; min-width: 0; }
.setup-content :deep([data-slot='input']) { height: 2.75rem; }
.input-icon { position: absolute; left: 12px; top: 50%; transform: translateY(-50%); width: 16px; height: 16px; color: var(--muted-foreground); z-index: 1; pointer-events: none; transition: color 0.2s ease; }
.input-field { padding-left: 36px; }
.input-wrapper:focus-within .input-icon { color: var(--primary); }
.input-wrapper:has(.password-toggle) .input-field { padding-inline-end: 2.75rem; }
.password-toggle {
  position: absolute;
  inset: 2px 2px 2px auto;
  display: grid;
  width: 2.5rem;
  place-items: center;
  border-radius: var(--radius);
  color: var(--muted-foreground);
  cursor: pointer;
}
.password-toggle:hover {
  color: var(--primary);
  background: color-mix(in oklab, var(--primary) 10%, transparent);
}
.test-item { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: .5rem; padding: 10px 14px; border-radius: 10px; background: var(--muted); border: 1px solid var(--border); transition: background-color 0.25s ease, border-color 0.25s ease; }
.test-item.success { border-color: oklch(0.6 0.2 145 / 0.3); background: oklch(0.6 0.2 145 / 0.04); }
.test-item.fail { border-color: oklch(0.6 0.25 25 / 0.3); background: oklch(0.6 0.25 25 / 0.04); }
@keyframes setup-step-enter { from { opacity: 0; transform: translateY(6px); } }
@media (prefers-reduced-motion: reduce) {
  .setup-content { animation: none; }
  .setup-progress span, .setup-toggle span, .setup-toggle span::after { transition: none; }
}
</style>
