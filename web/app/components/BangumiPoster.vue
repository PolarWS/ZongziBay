<script setup lang="ts">
import { computed, ref } from 'vue'

const props = defineProps<{ image?: string | null }>()

const useOriginal = ref(false)
const failed = ref(false)
const posterPath = computed(() => {
  if (useOriginal.value || !props.image) return null
  // 旧版周历缓存中的 Bangumi 原图也可直接生成缩略图。
  const match = /^https?:\/\/lain\.bgm\.tv\/pic\/cover\/l\/([a-f0-9]{2}\/[a-f0-9]{2}\/[0-9]+_[a-zA-Z0-9]+\.(?:jpe?g|png|webp|gif))$/.exec(props.image)
  return match?.[1] ?? null
})

const src = computed(() => posterPath.value ? `/api/v1/bangumi/poster/320/${posterPath.value}` : props.image)
const srcset = computed(() => posterPath.value ? `${src.value} 1x, /api/v1/bangumi/poster/640/${posterPath.value} 2x` : undefined)

function handleError() {
  if (posterPath.value) useOriginal.value = true
  else failed.value = true
}
</script>

<template>
  <img
    v-if="src && !failed"
    :key="src"
    :srcset="srcset"
    :src="src"
    alt=""
    referrerpolicy="no-referrer"
    class="w-full h-full object-cover transition-transform duration-500 group-hover:scale-105"
    loading="lazy"
    decoding="async"
    @error="handleError"
  />
  <div v-else class="w-full h-full flex items-center justify-center bg-muted text-muted-foreground text-sm">
    无海报
  </div>
</template>
