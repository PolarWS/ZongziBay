<script setup lang="ts">
import { computed } from 'vue'
import { Captions, File, FileArchive, FileImage, FileMusic, FileText, Film } from 'lucide-vue-next'
import { getExt } from '@/utils/renamer'

const props = defineProps<{ filename: string }>()

const fileTypes = [
  { icon: Film, extensions: ['.mp4', '.mkv', '.avi', '.mov', '.flv', '.wmv', '.m4v', '.webm', '.ts', '.m2ts', '.rmvb', '.mpg', '.mpeg', '.vob'] },
  { icon: Captions, extensions: ['.srt', '.ass', '.ssa', '.vtt', '.sub', '.idx', '.sup'] },
  { icon: FileMusic, extensions: ['.mp3', '.flac', '.aac', '.m4a', '.ogg', '.opus', '.wav', '.wma', '.ac3', '.eac3', '.dts', '.mka', '.aiff'] },
  { icon: FileImage, extensions: ['.jpg', '.jpeg', '.png', '.gif', '.webp', '.avif', '.bmp', '.svg', '.tif', '.tiff', '.heic'] },
  { icon: FileArchive, extensions: ['.zip', '.rar', '.7z', '.tar', '.gz', '.bz2', '.xz', '.tgz'] },
  { icon: FileText, extensions: ['.txt', '.nfo', '.md', '.pdf', '.doc', '.docx', '.odt', '.log'] },
]

const icon = computed(() => {
  const extension = getExt(props.filename)
  return fileTypes.find(type => type.extensions.includes(extension))?.icon ?? File
})
</script>

<template>
  <component :is="icon" class="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
</template>
