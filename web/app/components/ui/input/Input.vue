<script setup lang="ts">
import type { HTMLAttributes } from "vue"
import { useVModel } from "@vueuse/core"
import { cn } from "@/utils/cn"

const props = defineProps<{
  defaultValue?: string | number
  modelValue?: string | number
  controlSize?: 'sm' | 'lg'
  class?: HTMLAttributes["class"]
}>()

const emits = defineEmits<{
  (e: "update:modelValue", payload: string | number): void
}>()

const modelValue = useVModel(props, "modelValue", emits, {
  passive: true,
  defaultValue: props.defaultValue,
})
const controlHeight = { sm: 'h-8', lg: 'h-10' }
</script>

<template>
  <input
    v-model="modelValue"
    data-slot="input"
    :class="cn(
      'form-field file:inline-flex file:h-7 file:border-0 file:bg-transparent file:text-sm file:font-medium file:text-foreground disabled:cursor-not-allowed disabled:opacity-50',
      controlSize ? controlHeight[controlSize] : 'h-9',
      props.class,
    )"
  >
</template>
