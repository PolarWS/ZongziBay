<script setup lang="ts">
import { CircleHelp } from 'lucide-vue-next'
import { PopoverContent, PopoverPortal, PopoverRoot, PopoverTrigger } from 'reka-ui'

defineProps<{ label: string }>()
</script>

<template>
  <PopoverRoot>
    <PopoverTrigger
      type="button"
      :aria-label="label"
      class="inline-flex size-11 shrink-0 cursor-pointer items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring sm:size-9"
    >
      <CircleHelp class="size-4" aria-hidden="true" />
    </PopoverTrigger>
    <PopoverPortal>
      <PopoverContent
        :aria-label="label"
        :side-offset="6"
        :collision-padding="16"
        class="z-50 w-72 max-w-[calc(100vw-2rem)] rounded-lg border border-border bg-popover px-3 py-2.5 text-sm leading-relaxed text-popover-foreground shadow-overlay"
      >
        <slot />
      </PopoverContent>
    </PopoverPortal>
  </PopoverRoot>
</template>
