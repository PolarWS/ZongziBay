<script setup lang="ts">
import type { Component } from 'vue'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'

interface DetailField {
  icon: Component
  label: string
  value: string | number | null | undefined
}

const props = defineProps<{
  source: string
  title: string
  icon: Component
  highlights?: DetailField[]
  fields: DetailField[]
}>()
const open = defineModel<boolean>('open', { default: false })
const hasValue = ({ value }: DetailField) => value != null && value !== '' && value !== '—'
const highlights = computed(() => (props.highlights ?? []).filter(hasValue))
const fields = computed(() => props.fields.filter(hasValue))
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="resource-detail flex max-h-[min(44rem,calc(100dvh-2rem))] flex-col gap-0 overflow-hidden p-0 sm:max-w-3xl max-sm:top-auto max-sm:bottom-0 max-sm:max-h-[calc(100dvh-1rem)] max-sm:max-w-full max-sm:translate-y-0 max-sm:rounded-b-none">
      <div class="min-h-0 overflow-y-auto overscroll-contain">
        <header class="resource-heading min-w-0 border-b border-border px-4 pb-5 pt-6 sm:px-7 sm:pb-7">
          <DialogDescription class="mb-3 flex items-center gap-2 pe-12 text-sm font-semibold text-foreground">
            <component :is="icon" class="size-4 shrink-0 text-primary" aria-hidden="true" />
            {{ source }}
          </DialogDescription>
          <DialogTitle class="text-left text-xl font-bold leading-snug [overflow-wrap:anywhere] sm:text-3xl">{{ title }}</DialogTitle>
        </header>

        <dl v-if="highlights.length" class="flex flex-wrap divide-x divide-border border-b border-border bg-muted/40">
          <div v-for="field in highlights" :key="field.label" class="flex min-w-[28%] flex-1 flex-col-reverse gap-1 px-3 py-3 sm:px-6 sm:py-4">
            <dt class="flex items-center gap-1.5 text-sm text-muted-foreground">
              <component :is="field.icon" class="size-3.5 shrink-0" aria-hidden="true" />
              {{ field.label }}
            </dt>
            <dd class="text-base font-bold tabular-nums [overflow-wrap:anywhere] sm:text-xl">{{ field.value }}</dd>
          </div>
        </dl>
        <dl v-if="fields.length" class="grid px-4 py-1 sm:grid-cols-2 sm:gap-x-8 sm:px-7 sm:py-3">
          <div v-for="field in fields" :key="field.label" class="flex min-w-0 items-baseline justify-between gap-3 border-b border-border/70 py-3 text-sm sm:py-4">
            <dt class="flex shrink-0 items-center gap-2 text-muted-foreground">
              <component :is="field.icon" class="size-4 shrink-0" aria-hidden="true" />
              {{ field.label }}
            </dt>
            <dd class="min-w-0 text-right font-medium [overflow-wrap:anywhere]">{{ field.value }}</dd>
          </div>
        </dl>
      </div>
      <footer v-if="$slots.actions" class="flex shrink-0 flex-wrap justify-end gap-2 border-t border-border bg-card px-4 pt-3 pb-[max(.75rem,env(safe-area-inset-bottom))] max-sm:[&>button]:h-11 max-sm:[&>button]:flex-1 sm:px-7">
        <slot name="actions" />
      </footer>
    </DialogContent>
  </Dialog>
</template>

<style scoped>
.resource-heading {
  background: linear-gradient(to bottom, color-mix(in oklab, var(--primary) 10%, var(--card)), var(--card));
}
</style>
