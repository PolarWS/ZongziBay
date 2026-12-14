<script setup lang="ts">
import qbittorrent from '@/assets/img/downloaders/qbittorrent-symbol.svg'
import transmission from '@/assets/img/downloaders/transmission-symbol.svg'
import aria2 from '@/assets/img/downloaders/aria2-symbol.svg'

const logos = { qbittorrent, transmission, aria2 }
defineProps<{ downloader: keyof typeof logos }>()
</script>

<template>
  <span
    aria-hidden="true"
    class="downloader-logo inline-block size-5 shrink-0 bg-primary"
    :style="{ maskImage: `url(${JSON.stringify(logos[downloader])})` }"
  />
</template>

<style scoped>
.downloader-logo {
  mask-position: center;
  mask-repeat: no-repeat;
  mask-size: contain;
}
</style>
