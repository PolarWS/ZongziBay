<script setup lang="ts">
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ArrowRight, Eye, EyeOff, Loader2, User, KeyRound } from 'lucide-vue-next'
import AuthBrand from '@/components/AuthBrand.vue'
import loginArtwork from '@/assets/img/zongzibay-chan-02.png'
import { toast } from 'vue-sonner'
import api from '@/api'
import { getSystemStatusApiV1SystemStatusGet } from '@/api/system'
import { sha256 } from '@/utils/crypto'

definePageMeta({
  layout: false,
})

const { setToken } = useAuth()

const username = ref('')
const password = ref('')
const showPassword = ref(false)
const loading = ref(false)
const { showZongzibayChan, init: initChan } = useZongzibayChan()

// 提交登录：校验后请求 token，成功则写 token 并跳转首页
const handleLogin = async () => {
  if (!username.value || !password.value) {
    toast.error('请输入用户名和密码')
    return
  }

  loading.value = true
  try {
    const res = await api.users.loginForAccessTokenApiV1UsersLoginPost(
      { username: username.value, password: await sha256(password.value) },
      { skipErrorHandler: true },
    )

    if (res.data?.access_token) {
      // Token 已写入 httpOnly Cookie；localStorage 只存登录标记
      setToken('authenticated')
      toast.success('登录成功')
      await navigateTo('/')
    }
  } catch (e: any) {
    toast.error(e.message || '登录失败，请检查用户名和密码')
  } finally {
    loading.value = false
  }
}

// 检查系统初始化状态，未初始化则跳转引导页
const checkInitAndRedirect = async () => {
  try {
    const res = await getSystemStatusApiV1SystemStatusGet({ skipErrorHandler: true })
    if (res.data && !res.data.initialized) {
      await navigateTo('/setup')
      return true
    }
  } catch {
    // 网络错误等，忽略
  }
  return false
}

// 页面加载时立即检查一次，3 秒后再检查一次（兜底客户端激活后的时序问题）
onMounted(async () => {
  initChan()
  const redirected = await checkInitAndRedirect()
  if (!redirected) {
    setTimeout(async () => {
      await checkInitAndRedirect()
    }, 3000)
  }
})
</script>

<template>
  <div class="login-page bg-background">
    <AuthBrand :artwork="showZongzibayChan ? loginArtwork : undefined" />
    <main class="login-main">
        <form class="login-form" @submit.prevent="handleLogin">
          <h1 class="mb-6 text-4xl font-bold tracking-tight sm:mb-8 lg:text-5xl">登录</h1>
          <div class="space-y-4">
            <div class="space-y-1.5">
              <Label for="username" class="text-sm font-medium text-foreground/75">用户名</Label>
              <div class="input-wrapper">
                <User class="input-icon" />
                <Input
                  id="username"
                  control-size="lg"
                  v-model="username"
                  placeholder="请输入用户名"
                  autocomplete="username"
                  class="input-field h-12"
                />
              </div>
            </div>
            <div class="space-y-1.5">
              <Label for="password" class="text-sm font-medium text-foreground/75">密码</Label>
              <div class="input-wrapper">
                <KeyRound class="input-icon" />
                <Input
                  id="password"
                  control-size="lg"
                  v-model="password"
                  :type="showPassword ? 'text' : 'password'"
                  placeholder="请输入密码"
                  autocomplete="current-password"
                  class="input-field h-12 pe-12"
                />
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  class="absolute end-0.5 top-1/2 size-11 -translate-y-1/2 text-muted-foreground hover:text-primary"
                  :aria-label="showPassword ? '隐藏密码' : '显示密码'"
                  @click="showPassword = !showPassword"
                >
                  <EyeOff v-if="showPassword" aria-hidden="true" />
                  <Eye v-else aria-hidden="true" />
                </Button>
              </div>
            </div>
          </div>

          <Button
            type="submit"
            size="lg"
            class="login-btn"
            :disabled="loading"
          >
            <span>{{ loading ? '登录中...' : '登录' }}</span>
            <Loader2 v-if="loading" class="login-arrow motion-safe:animate-spin" aria-hidden="true" />
            <ArrowRight v-else class="login-arrow" aria-hidden="true" />
          </Button>
        </form>
    </main>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100svh;
  display: grid;
  grid-template-rows: auto 1fr;
  color: var(--foreground);
}

.login-main {
  display: grid;
  justify-items: center;
  align-items: start;
  min-width: 0;
  padding: clamp(1.75rem, 6vw, 3.5rem) clamp(1.25rem, 5vw, 4rem) 3rem;
}

.login-form {
  width: min(100%, 25rem);
  animation: login-enter 420ms ease-out both;
}

.input-wrapper {
  position: relative;
}

.input-icon {
  position: absolute;
  left: 12px;
  top: 50%;
  transform: translateY(-50%);
  width: 16px;
  height: 16px;
  color: var(--muted-foreground);
  z-index: 1;
  pointer-events: none;
  transition: color 0.2s ease;
}

.input-field {
  padding-left: 36px;
}

.input-wrapper:focus-within .input-icon {
  color: var(--primary);
}

.login-btn {
  display: grid;
  grid-template-columns: 1rem 1fr 1rem;
  width: 100%;
  height: 3rem;
  margin-top: 1.75rem;
  padding-inline: 1rem;
  font-weight: 600;
  border-radius: var(--radius);
  letter-spacing: 0.02em;
}

.login-btn:disabled {
  cursor: not-allowed;
}

.login-btn > span { grid-column: 2; }
.login-arrow { grid-column: 3; transition: transform 150ms ease; }
.login-btn:hover .login-arrow { transform: translateX(3px); }

@keyframes login-enter {
  from { opacity: 0; transform: translateY(12px); }
}

@media (min-width: 1024px) {
  .login-page {
    grid-template-rows: auto;
    grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr);
  }

  .login-main { align-items: center; }
}

@media (prefers-reduced-motion: reduce) {
  .login-form { animation: none; }
  .login-arrow { transition: none; }
}
</style>
