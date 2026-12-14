<script setup lang="ts">
import type { RadioGroupItemProps } from "reka-ui"
import type { HTMLAttributes } from "vue"
import { reactiveOmit } from "@vueuse/core"
import { Check, CircleIcon } from "lucide-vue-next"
import {
  RadioGroupIndicator,
  RadioGroupItem,
  useForwardProps,
} from "reka-ui"
import { cn } from "@/utils/cn"

const props = defineProps<RadioGroupItemProps & {
  class?: HTMLAttributes["class"]
  variant?: 'card'
}>()

const delegatedProps = reactiveOmit(props, "class", "variant")

const forwardedProps = useForwardProps(delegatedProps)
</script>

<template>
  <RadioGroupItem
    data-slot="radio-group-item"
    v-bind="forwardedProps"
    :class="
      cn(
        'border-input border transition-colors outline-none focus-visible:border-primary focus-visible:ring-2 focus-visible:ring-ring/40 aria-invalid:border-destructive disabled:cursor-not-allowed disabled:opacity-50',
        variant === 'card'
          ? 'group flex h-11 min-w-0 cursor-pointer items-center gap-2 rounded-lg bg-background px-3 text-left text-sm font-medium hover:bg-muted data-[state=checked]:border-primary data-[state=checked]:bg-primary/10 data-[state=checked]:text-primary'
          : 'aspect-square size-4 shrink-0 rounded-full text-primary dark:bg-input/30 aria-invalid:ring-destructive/20 dark:aria-invalid:ring-destructive/40',
        props.class,
      )
    "
  >
    <template v-if="variant === 'card'">
      <slot />
      <span class="ml-auto grid size-4 shrink-0 place-items-center rounded-full border border-input group-data-[state=checked]:border-primary group-data-[state=checked]:bg-primary group-data-[state=checked]:text-primary-foreground" aria-hidden="true">
        <RadioGroupIndicator class="flex">
          <Check class="size-3" />
        </RadioGroupIndicator>
      </span>
    </template>
    <RadioGroupIndicator
      v-else
      data-slot="radio-group-indicator"
      class="relative flex items-center justify-center"
    >
      <slot>
        <CircleIcon class="fill-primary absolute top-1/2 left-1/2 size-2 -translate-x-1/2 -translate-y-1/2" />
      </slot>
    </RadioGroupIndicator>
  </RadioGroupItem>
</template>
