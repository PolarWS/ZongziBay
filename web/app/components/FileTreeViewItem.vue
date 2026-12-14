<script setup lang="ts">
import { computed, inject, type Ref } from 'vue'
import { Checkbox } from '@/components/ui/checkbox'
import FileTypeIcon from './FileTypeIcon.vue'
import { Folder, FolderOpen, ChevronRight, ChevronDown, Minus, Check } from 'lucide-vue-next'

const props = defineProps<{
  node: any
  indentGuides: boolean[] // true = draw vertical line, false = empty space
  isLast: boolean
  collapsedKeys: Set<string>
}>()

const emit = defineEmits(['toggleExpand', 'toggleCheck'])
const fileTreeFiles = inject<Ref<any[]>>('fileTreeFiles')

const isFolder = computed(() => !props.node.isFile)
const isExpanded = computed(() => !props.collapsedKeys.has(props.node.key))

const folderCheckState = computed(() => {
  if (!isFolder.value) return false 
  return props.node.checkState ?? false
})

const handleFolderCheck = () => {
    emit('toggleCheck', props.node, folderCheckState.value)
}

const formatSz = (s: number) => {
    if (!Number.isFinite(s) || s <= 0) return ''
    const units = ['B', 'KB', 'MB', 'GB', 'TB']
    let i = 0
    let v = s
    while (v >= 1024 && i < units.length - 1) { v /= 1024; i++ }
    return `${v.toFixed(2)} ${units[i]}`
}

const toggleExpand = () => {
    emit('toggleExpand', props.node.key)
}

const handleNameClick = () => {
    if (isFolder.value) {
        handleFolderCheck(!folderCheckState.value)
    } else {
        if (props.node.file) {
            props.node.file.checked = !props.node.file.checked
        }
    }
}
</script>

<template>
  <div>
    <div 
      class="flex hover:bg-muted/50 rounded group select-none relative"
    >
      <div class="flex shrink-0">
          <div 
             v-for="(hasLine, i) in indentGuides" 
             :key="i" 
             class="relative w-3 sm:w-5"
          >
             <div v-if="hasLine" class="absolute left-1.5 top-0 bottom-0 w-px bg-border sm:left-2.5"></div>
          </div>
          
          <div class="relative w-3 sm:w-5">
             <div 
               class="absolute left-1.5 top-0 w-px bg-border sm:left-2.5"
               :class="isLast ? 'h-1/2' : 'h-full'"
             ></div>
             <div class="absolute left-1.5 top-1/2 h-px w-1.5 bg-border sm:left-2.5 sm:w-2.5"></div>
          </div>
      </div>

      <div class="flex min-h-11 min-w-0 flex-1 items-center gap-1.5 pr-2 sm:min-h-8">
          <button
            v-if="isFolder"
            type="button"
            class="grid size-11 shrink-0 cursor-pointer place-items-center rounded-md transition-colors hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring sm:size-6"
            :aria-expanded="isExpanded"
            :aria-label="`${isExpanded ? '折叠' : '展开'} ${node.name}`"
            @click.stop="toggleExpand"
          >
            <ChevronDown v-if="isExpanded" class="w-4 h-4 text-muted-foreground" />
            <ChevronRight v-else class="w-4 h-4 text-muted-foreground" />
          </button>

          <div v-if="isFolder" class="grid size-11 shrink-0 place-items-center sm:size-6">
            <Checkbox
              :model-value="folderCheckState"
              class="relative max-sm:after:absolute max-sm:after:-inset-3.5"
              :aria-label="`选择文件夹 ${node.name} 中的所有文件`"
              @update:model-value="handleFolderCheck"
            >
              <Minus v-if="folderCheckState === 'indeterminate'" class="size-3.5" />
              <Check v-else class="size-3.5" />
            </Checkbox>
          </div>

          <div v-if="!isFolder && node.file" class="grid size-11 shrink-0 place-items-center sm:size-6">
             <Checkbox 
               v-model="node.file.checked"
               class="relative max-sm:after:absolute max-sm:after:-inset-3.5"
               :aria-label="`选择 ${node.name}`"
             />
          </div>

          <FolderOpen v-if="isFolder && isExpanded" class="size-4 shrink-0 text-primary" aria-hidden="true" />
          <Folder v-else-if="isFolder" class="size-4 shrink-0 text-primary" aria-hidden="true" />
          <FileTypeIcon v-else :filename="node.file?.name || node.file?.path || node.name" />

          <button
            type="button"
            class="min-w-0 flex-1 cursor-pointer truncate rounded py-2 text-left text-sm focus-visible:outline-2 focus-visible:outline-ring sm:py-1"
            :title="node.name"
            :aria-label="isFolder ? `切换 ${node.name} 中的文件选中状态` : `切换 ${node.name} 的选中状态`"
            @click.stop="handleNameClick"
          >
            {{ node.name }}
          </button>

          <span class="shrink-0 text-xs tabular-nums text-muted-foreground">
            {{ formatSz(node.size) }}
          </span>
      </div>
    </div>

    <div v-if="isFolder && isExpanded">
      <FileTreeViewItem 
        v-for="(child, index) in node.children" 
        :key="child.key" 
        :node="child" 
        :indent-guides="[...indentGuides, !isLast]"
        :is-last="index === node.children.length - 1"
        :collapsed-keys="collapsedKeys"
        @toggle-expand="$emit('toggleExpand', $event)"
        @toggle-check="(n, v) => $emit('toggleCheck', n, v)"
      />
    </div>
  </div>
</template>
