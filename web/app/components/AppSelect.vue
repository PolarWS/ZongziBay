<script setup lang="ts" generic="T extends string | number">
import { Check, ChevronDown } from 'lucide-vue-next'
import {
  SelectContent, SelectIcon, SelectItem, SelectItemIndicator, SelectItemText,
  SelectPortal, SelectRoot, SelectTrigger, SelectValue, SelectViewport,
} from 'reka-ui'

const props = defineProps<{
  label: string
  options: ReadonlyArray<{ label: string, value: T }>
  embedded?: boolean
}>()
const selected = defineModel<T>({ required: true })

function updateSelected(value: unknown) {
  const option = props.options.find(option => option.value === value)
  if (option) selected.value = option.value
}
</script>

<template>
  <SelectRoot :model-value="selected" @update:model-value="updateSelected">
    <SelectTrigger
      type="button"
      :aria-label="label"
      class="inline-flex h-11 shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap text-[13px] text-foreground transition-colors hover:bg-primary/10 focus-visible:outline-2 focus-visible:outline-ring sm:text-sm"
      :class="embedded
        ? 'rounded-s-md border-e border-border px-2.5 font-semibold'
        : 'rounded-lg border border-input bg-background px-2.5 hover:border-primary'"
    >
      <slot name="icon" />
      <SelectValue />
      <SelectIcon as-child><ChevronDown class="ms-auto size-3.5 text-muted-foreground" aria-hidden="true" /></SelectIcon>
    </SelectTrigger>
    <SelectPortal>
      <SelectContent
        :aria-label="label"
        position="popper"
        align="start"
        :side-offset="6"
        :collision-padding="12"
        class="z-[70] min-w-[max(8rem,var(--reka-select-trigger-width))] overflow-hidden rounded-lg border border-border bg-popover text-popover-foreground shadow-overlay"
      >
        <SelectViewport class="max-h-[var(--reka-select-content-available-height)] overflow-y-auto p-1">
          <SelectItem
            v-for="option in options"
            :key="option.value"
            :value="option.value"
            class="flex min-h-11 cursor-pointer items-center gap-3 rounded-md px-2.5 text-sm outline-none data-[highlighted]:bg-muted data-[state=checked]:text-primary"
          >
            <SelectItemText>{{ option.label }}</SelectItemText>
            <SelectItemIndicator class="ms-auto"><Check class="size-4" aria-hidden="true" /></SelectItemIndicator>
          </SelectItem>
        </SelectViewport>
      </SelectContent>
    </SelectPortal>
  </SelectRoot>
</template>
