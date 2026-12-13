<script setup lang="ts">
import Search from '~/components/Search.vue'
import TaskList from '~/components/TaskList.vue'
import AppSelect from '@/components/AppSelect.vue'
import homeArtwork from '@/assets/img/zongzibay-chan-01.png'
import {
  ArrowUpRight, Clapperboard, Clock3, Film, Github, Tv,
} from 'lucide-vue-next'

const searchTypes = [
  { value: 'movie', label: '电影', icon: Clapperboard },
  { value: 'tv', label: '剧集', icon: Tv },
] as const

const DEFAULT_TYPE_KEY = 'zongzi_default_type'
const type = ref<'movie' | 'tv'>('tv')
const { showZongzibayChan } = useZongzibayChan()

const REFRESH_INTERVAL_KEY = 'zongzi_task_refresh_interval'
const refreshIntervalOptions = [
  { label: '5 秒', value: 5 },
  { label: '10 秒', value: 10 },
  { label: '30 秒', value: 30 },
  { label: '1 分钟', value: 60 },
  { label: '关闭', value: 0 },
]
const refreshIntervalSeconds = ref(5)
const refreshIntervalMs = computed(() => refreshIntervalSeconds.value * 1000)
const availableRefreshIntervals = computed(() =>
  refreshIntervalOptions.some(option => option.value === refreshIntervalSeconds.value)
    ? refreshIntervalOptions
    : [...refreshIntervalOptions, { label: `${refreshIntervalSeconds.value} 秒`, value: refreshIntervalSeconds.value }]
)

function saveRefreshInterval(value: number) {
  localStorage.setItem(REFRESH_INTERVAL_KEY, String(value))
}

onMounted(() => {
  const saved = localStorage.getItem(DEFAULT_TYPE_KEY)
  if (saved === 'movie' || saved === 'tv') type.value = saved
  const intervalSaved = localStorage.getItem(REFRESH_INTERVAL_KEY)
  if (intervalSaved !== null) {
    const value = Number(intervalSaved)
    if (Number.isFinite(value) && value >= 0) refreshIntervalSeconds.value = value
  }
})
</script>

<template>
  <div class="home-page">
    <section class="home-search" aria-labelledby="home-search-title">
      <div class="home-search-art" aria-hidden="true">
        <img v-if="showZongzibayChan" class="home-mascot" :src="homeArtwork" alt="" fetchpriority="high" />
        <div v-else class="home-brand-mark" />
      </div>

      <div class="home-search-content">
        <h1 id="home-search-title">资源搜索</h1>
        <fieldset class="home-search-types hidden md:flex">
          <legend class="sr-only">资源类型</legend>
          <label v-for="option in searchTypes" :key="option.value" class="home-search-type">
            <input v-model="type" type="radio" name="home-search-type" :value="option.value" class="sr-only" />
            <span>
              <component :is="option.icon" class="size-4" aria-hidden="true" />{{ option.label }}
            </span>
          </label>
        </fieldset>

        <Search :type="type">
          <template #type-control>
            <AppSelect v-model="type" label="资源类型" :options="searchTypes" embedded />
          </template>
        </Search>
      </div>
    </section>

    <nav class="home-shortcuts" aria-label="首页快捷入口">
      <NuxtLink to="/recommend?type=movie" class="home-shortcut">
        <span class="home-shortcut-icon"><Film class="size-5" aria-hidden="true" /></span>
        <span>电影推荐</span>
        <ArrowUpRight class="home-shortcut-arrow size-4" aria-hidden="true" />
      </NuxtLink>
      <NuxtLink to="/recommend?type=tv" class="home-shortcut">
        <span class="home-shortcut-icon"><Tv class="size-5" aria-hidden="true" /></span>
        <span>剧集推荐</span>
        <ArrowUpRight class="home-shortcut-arrow size-4" aria-hidden="true" />
      </NuxtLink>
      <NuxtLink to="/recommend?type=anime" class="home-shortcut">
        <span class="home-shortcut-icon"><Clapperboard class="size-5" aria-hidden="true" /></span>
        <span>番剧推荐</span>
        <ArrowUpRight class="home-shortcut-arrow size-4" aria-hidden="true" />
      </NuxtLink>
      <a
        class="home-shortcut home-github"
        href="https://github.com/PolarWS/ZongziBay"
        target="_blank"
        rel="noopener noreferrer"
        aria-label="GitHub 项目与使用指引"
      >
        <span class="home-shortcut-icon"><Github class="size-5 sm:size-[1.375rem]" aria-hidden="true" /></span>
        <span>GitHub 指引</span>
        <ArrowUpRight class="home-shortcut-arrow size-4" aria-hidden="true" />
      </a>
    </nav>

    <TaskList :refresh-interval-ms="refreshIntervalMs">
      <template #toolbar>
        <AppSelect
          v-model="refreshIntervalSeconds"
          label="任务自动刷新间隔"
          :options="availableRefreshIntervals"
          @update:model-value="saveRefreshInterval"
        >
          <template #icon><Clock3 class="size-4 text-muted-foreground" aria-hidden="true" /></template>
        </AppSelect>
      </template>
    </TaskList>
  </div>
</template>

<style scoped>
.home-page {
  display: grid;
  min-width: 0;
  gap: clamp(1.25rem, 3vw, 2rem);
}

.home-search {
  position: relative;
  z-index: 1;
  isolation: isolate;
  padding: clamp(1.25rem, 4vw, 3.5rem);
  border-radius: calc(var(--radius) * 2.5);
  background: var(--primary);
  color: var(--color-neutral-950);
}

.home-search-content {
  display: grid;
  position: relative;
  width: min(62%, 37rem);
  gap: 1rem;
}

.home-search-content h1 {
  justify-self: start;
  margin-bottom: .25rem;
  font-size: clamp(2.15rem, 5.4vw, 4.65rem);
  font-weight: 750;
  letter-spacing: -.055em;
  line-height: 1.08;
}

.home-search-types {
  gap: .375rem;
}

.home-search-type span {
  display: flex;
  min-height: 2.75rem;
  align-items: center;
  justify-content: center;
  gap: .5rem;
  padding-inline: .875rem;
  border: 1px solid transparent;
  border-radius: var(--radius);
  cursor: pointer;
  font-size: .875rem;
  font-weight: 600;
  transition: background-color 160ms ease, color 160ms ease;
}

.home-search-type span:hover { background-color: rgb(255 255 255 / 30%); }
.home-search-type input:checked + span {
  border-color: rgb(255 255 255 / 50%);
  background: var(--primary-foreground);
  color: var(--primary);
}
.home-search-type input:focus-visible + span {
  outline: 2px solid var(--primary-foreground);
  outline-offset: 2px;
}

.home-search-art {
  position: absolute;
  z-index: -1;
  inset: 0;
  overflow: hidden;
  border-radius: inherit;
  pointer-events: none;
  background-image:
    linear-gradient(to right, rgb(255 255 255 / 15%) 1px, transparent 1px),
    linear-gradient(to bottom, rgb(255 255 255 / 15%) 1px, transparent 1px);
  background-size: 2.5rem 2.5rem;
}

.home-search-art::before {
  position: absolute;
  inset: 55% -6rem auto auto;
  width: clamp(22rem, 43vw, 37rem);
  aspect-ratio: 1;
  transform: translateY(-50%);
  border: 1px solid rgb(255 255 255 / 43%);
  border-radius: 50%;
  outline: 1px solid rgb(255 255 255 / 24%);
  outline-offset: 1.125rem;
  content: '';
}

.home-mascot, .home-brand-mark {
  position: absolute;
  animation: home-art-enter 580ms cubic-bezier(.2, .75, .2, 1) both;
}

.home-mascot {
  inset: 0 0 0 auto;
  width: auto;
  height: 100%;
  max-width: 40%;
  object-fit: contain;
  object-position: right bottom;
}

.home-brand-mark {
  inset-inline-end: clamp(1rem, 5vw, 4.5rem);
  inset-block-end: -6rem;
  width: clamp(14rem, 30vw, 24rem);
  aspect-ratio: 1;
  background: rgb(255 255 255 / 34%);
  mask: url('../assets/img/zongzibay_logo.svg') center / contain no-repeat;
}

.home-shortcuts {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: .375rem;
  padding-block: .375rem;
  border-block: 1px solid var(--border);
}

.home-shortcut {
  position: relative;
  display: flex;
  min-width: 0;
  min-height: 4.5rem;
  align-items: center;
  justify-content: center;
  gap: .5rem;
  border-radius: var(--radius);
  font-size: .875rem;
  font-weight: 600;
  white-space: nowrap;
  transition: background-color 150ms ease;
}
.home-shortcut-icon {
  display: grid;
  width: 2.5rem;
  height: 2.5rem;
  place-items: center;
  color: var(--primary);
  background: var(--muted);
  border-radius: var(--radius);
}
.home-shortcut-arrow {
  color: var(--muted-foreground);
  transition: transform 150ms ease;
}
.home-shortcut:hover { background: var(--muted); }
.home-shortcut:hover .home-shortcut-arrow { transform: translate(2px, -2px); }
.home-shortcut:focus-visible { outline: 2px solid var(--ring); outline-offset: -2px; }

@keyframes home-art-enter {
  from { opacity: 0; translate: 0 1.25rem; }
}

@media (width < 48rem) {
  .home-search { --art-height: 9.25rem; padding: 0; background: transparent; }
  .home-search-content { width: 100%; gap: .5rem; }
  .home-search-content h1 {
    display: grid;
    min-height: var(--art-height);
    align-items: center;
    margin: 0;
    padding-inline-start: 1rem;
    font-size: clamp(1.875rem, 8vw, 2.5rem);
  }
  .home-search-art {
    inset: 0 0 auto;
    height: var(--art-height);
    background-color: var(--primary);
    background-size: 1.75rem 1.75rem;
  }
  .home-search-art::before {
    inset: 51% -2rem auto auto;
    width: clamp(9.5rem, 41vw, 13rem);
    outline-offset: .625rem;
  }
  .home-brand-mark { inset: .875rem .75rem auto auto; width: clamp(5.75rem, 26vw, 9rem); }
}

@media (width < 55rem) {
  .home-shortcuts {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    padding-block: .5rem;
  }
  .home-shortcut {
    min-height: 4rem;
    flex-direction: column;
    gap: .3125rem;
    font-size: .8125rem;
  }
  .home-shortcut-icon { width: 2rem; height: 2rem; border-radius: 50%; }
  .home-shortcut-icon svg { width: 1.125rem; height: 1.125rem; }
  .home-shortcut-arrow { display: none; }
}

@media (prefers-reduced-motion: reduce) {
  .home-mascot, .home-brand-mark { animation: none; }
  .home-search-type span, .home-shortcut, .home-shortcut-arrow { transition: none; }
}
</style>
