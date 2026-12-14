<script setup lang="ts">
defineProps<{
  label: string
  tone?: 'success' | 'active' | 'seeding' | 'warning' | 'error' | 'neutral'
  title?: string
}>()
</script>

<template>
  <span
    class="task-status-badge inline-flex max-w-full items-center gap-1 rounded-md bg-muted px-1.5 py-1 text-xs font-medium text-muted-foreground"
    :class="tone"
    :title="title ?? label"
  >
    <span
      class="task-status-dot size-1.5 shrink-0 rounded-full bg-current"
      :class="{
        'text-primary': tone === 'success',
        'text-blue-600 dark:text-blue-400': tone === 'active',
        'text-purple-600 dark:text-purple-400': tone === 'seeding',
        'text-amber-600 dark:text-amber-400': tone === 'warning',
        'text-destructive': tone === 'error',
      }"
      aria-hidden="true"
    />
    <span class="truncate">{{ label }}</span>
  </span>
</template>
