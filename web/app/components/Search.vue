<script setup lang="ts">
import { ArrowRight, Search as SearchIcon, Clapperboard, Tv } from 'lucide-vue-next'
import { watchDebounced, onClickOutside } from '@vueuse/core'
import { getSuggestionsApiV1TmdbSuggestionsGet } from '@/api/tmdb'
import { Button } from '@/components/ui/button'

const props = withDefaults(defineProps<{ type: 'movie' | 'tv' }>(), { type: 'movie' })
const searchQuery = ref('')
const isFocused = ref(false)
const containerRef = ref<HTMLElement | null>(null)
const router = useRouter()
let suggestionRequest = 0

const suggestions = ref<string[]>([])
const placeholderText = computed(() => (props.type === 'movie' ? '搜索电影...' : '搜索剧集...'))

onClickOutside(containerRef, () => {
  isFocused.value = false
})

const handleSelect = (item: string) => {
  searchQuery.value = item
  isFocused.value = false
  submit()
}

const fetchSuggestions = async () => {
  const q = searchQuery.value.trim()
  const type = props.type
  const request = ++suggestionRequest
  if (!q) {
    suggestions.value = []
    return
  }
  try {
    const res = await getSuggestionsApiV1TmdbSuggestionsGet({ query: q, limit: 8, type } as any)
    if (request === suggestionRequest && q === searchQuery.value.trim() && type === props.type) {
      suggestions.value = res?.data?.suggestions ?? []
    }
  } catch {
    if (request === suggestionRequest) suggestions.value = []
  }
}

watchDebounced(
  () => searchQuery.value,
  () => {
    fetchSuggestions()
  },
  { debounce: 300, maxWait: 800 }
)

// 切换电影/剧集时刷新补全（或清空）
watch(
  () => props.type,
  () => {
    suggestions.value = []
    fetchSuggestions()
  }
)

const submit = () => {
  const q = searchQuery.value.trim()
  if (!q) return
  isFocused.value = false
  router.push({ path: `/${props.type}`, query: { q } })
}

function onFocusOut(event: FocusEvent) {
  if (event.relatedTarget instanceof Node && containerRef.value?.contains(event.relatedTarget)) return
  isFocused.value = false
}
</script>

<template>
  <div ref="containerRef" class="min-w-0" @focusout="onFocusOut">
    <form class="relative" role="search" @submit.prevent="submit" @keydown.esc="isFocused = false">
      <div class="search-controls grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2" :class="{ 'search-controls--with-type': $slots['type-control'] }">
        <div v-if="$slots['type-control']" class="md:hidden" @focusin="isFocused = false">
          <slot name="type-control" />
        </div>
        <div class="relative min-w-0">
          <Input
            id="home-resource-search"
            v-model="searchQuery"
            class="search-input peer h-12 ps-10"
            :aria-label="placeholderText"
            :placeholder="placeholderText"
            type="search"
            autocomplete="off"
            @focus="isFocused = true"
            @input="isFocused = true; suggestions = []"
          />
          <SearchIcon class="search-icon pointer-events-none absolute start-3 top-1/2 size-[1.125rem] -translate-y-1/2 text-muted-foreground peer-focus:text-primary" aria-hidden="true" />
        </div>
        <Button type="submit" class="search-submit h-12 border border-primary-foreground/65 px-3.5 sm:px-5">
          搜索 <ArrowRight class="size-4 max-sm:hidden" aria-hidden="true" />
        </Button>
      </div>
      <ul v-if="isFocused && suggestions.length" aria-label="搜索建议" class="absolute top-full z-20 mt-2 max-h-64 w-full overflow-auto rounded-lg border border-border bg-popover p-1 text-popover-foreground shadow-overlay">
        <li v-for="(item, index) in suggestions" :key="index">
          <button
            type="button"
            class="flex min-h-11 w-full cursor-pointer items-center gap-3 rounded-md px-3 text-start text-sm transition-colors hover:bg-primary/10 focus-visible:bg-primary/10 focus-visible:outline-ring"
            @click="handleSelect(item)"
          >
            <component :is="props.type === 'movie' ? Clapperboard : Tv" class="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
            <span class="truncate">{{ item }}</span>
          </button>
        </li>
      </ul>
    </form>
  </div>
</template>

<style scoped>
@media (width < 48rem) {
  .search-controls--with-type {
    grid-template-columns: auto minmax(0, 1fr) auto;
    gap: 0;
    padding: 2px;
    border: 1px solid var(--input);
    border-radius: calc(var(--radius) + 2px);
    background: var(--background);
  }

  .search-controls--with-type:focus-within {
    border-color: var(--ring);
    outline: 2px solid color-mix(in oklab, var(--ring) 30%, transparent);
  }

  .search-controls--with-type .search-input {
    height: 2.75rem;
    padding-inline: .5rem;
    border: 0;
    outline: 0;
    background: transparent;
  }

  .search-controls--with-type .search-icon { display: none; }
  .search-controls--with-type .search-submit {
    height: 2.75rem;
    padding-inline: .75rem;
    border: 0;
  }
}
</style>
