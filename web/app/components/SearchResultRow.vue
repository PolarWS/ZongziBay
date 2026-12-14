<script setup lang="ts">
defineProps<{ title: string; compact?: boolean }>()
const emit = defineEmits<{ open: [] }>()
</script>

<template>
  <li
    class="grid cursor-pointer gap-2 transition-colors sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center sm:gap-4"
    :class="compact
      ? 'grid-cols-[minmax(0,1fr)_auto] items-center px-3 py-2.5 hover:bg-primary/5 focus-within:bg-primary/5 sm:px-4 sm:py-3'
      : 'rounded-xl border border-border bg-card px-3.5 py-3 hover:border-primary/60 focus-within:border-primary/60 sm:px-5 sm:py-4'"
    @click="emit('open')"
  >
    <div class="min-w-0" :class="compact ? 'space-y-1' : 'space-y-2'">
      <button
        type="button"
        class="max-w-full cursor-pointer rounded-sm text-left text-sm font-semibold leading-snug [overflow-wrap:anywhere] text-foreground hover:underline focus-visible:outline-2 focus-visible:outline-ring"
        @click.stop="emit('open')"
      >
        {{ title }}
      </button>
      <div class="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-muted-foreground sm:gap-x-4 sm:text-sm">
        <slot />
      </div>
    </div>
    <div v-if="$slots.actions" class="flex flex-wrap items-center justify-end gap-2 max-sm:[&>[data-slot=button]]:min-h-11 max-sm:[&>[data-slot=button]]:min-w-11" @click.stop>
      <slot name="actions" />
    </div>
  </li>
</template>
