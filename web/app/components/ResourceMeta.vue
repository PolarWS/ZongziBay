<script setup lang="ts">
import type { Component } from 'vue'

defineProps<{
  icon: Component
  label: string
  value: string | number
}>()
</script>

<template>
  <span class="inline-flex min-w-0 items-center gap-1.5" :title="`${label} ${value}`">
    <component :is="icon" class="size-3.5 shrink-0" aria-hidden="true" />
    <span class="sr-only">{{ label }} </span>
    <span class="truncate tabular-nums">{{ value }}</span>
  </span>
</template>
