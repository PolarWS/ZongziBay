<script setup lang="ts">
defineProps<{
  artwork?: string
  compact?: boolean
}>()
</script>

<template>
  <aside class="brand-panel" :class="{ 'brand-panel--compact': compact }" aria-label="ZongziBay">
    <div class="brand-geometry" aria-hidden="true" />
    <div class="brand-signature">
      <span class="brand-wordmark" role="img" aria-label="ZongziBay" />
    </div>
    <slot />
    <img v-if="artwork" :src="artwork" alt="" class="brand-artwork" fetchpriority="high" />
    <span v-else class="brand-mark" aria-hidden="true" />
  </aside>
</template>

<style scoped>
.brand-panel {
  position: relative;
  isolation: isolate;
  display: flex;
  min-height: clamp(10rem, 56vw, 16rem);
  min-width: 0;
  overflow: hidden;
  flex-direction: column;
  justify-content: center;
  padding: 1.25rem clamp(1rem, 5vw, 4rem);
  color: var(--foreground);
  background-color: var(--primary);
  background-image:
    linear-gradient(to right, #fff2 1px, transparent 1px),
    linear-gradient(to bottom, #fff2 1px, transparent 1px);
  background-size: 2.5rem 2.5rem;
}

.brand-signature {
  position: relative;
  z-index: 2;
  width: min(54%, 16rem);
  align-self: flex-start;
  animation: brand-entry 550ms cubic-bezier(.2, .75, .2, 1) both;
}

.brand-wordmark {
  display: block;
  width: 100%;
  aspect-ratio: 3376 / 1000;
  background: var(--primary-foreground);
  mask: url('../assets/img/zongzibay.svg') center / contain no-repeat;
}

.brand-geometry {
  position: absolute;
  z-index: -1;
  inset: -55% -35% auto auto;
  width: clamp(22rem, 65vw, 64rem);
  aspect-ratio: 1;
  rotate: 28deg;
  border-radius: 18%;
  border: 1px solid #fff7;
  background: color-mix(in oklab, var(--primary) 90%, white);
  animation: geometry-entry 1200ms cubic-bezier(.16, 1, .3, 1) both;
}

.brand-geometry::before,
.brand-geometry::after {
  position: absolute;
  inset: 1.1rem;
  content: '';
  border: 1px solid #fff5;
  border-radius: inherit;
}

.brand-geometry::after {
  inset: 2.2rem;
}

.brand-artwork,
.brand-mark {
  position: absolute;
  pointer-events: none;
  animation: artwork-entry 950ms 55ms cubic-bezier(.16, 1, .3, 1) both;
}

.brand-artwork {
  right: -2%;
  bottom: -20%;
  width: min(18rem, 49%);
  max-width: none;
  height: auto;
}

.brand-mark {
  right: 1rem;
  bottom: -1rem;
  width: 9rem;
  aspect-ratio: 655 / 620;
  background: #fff5;
  mask: url('../assets/img/zongzibay_logo.svg') center / contain no-repeat;
}

.brand-panel--compact {
  min-height: 5.75rem;
}

.brand-panel--compact .brand-signature {
  width: 10rem;
}

.brand-panel--compact .brand-artwork {
  top: .625rem;
  right: 0;
  bottom: auto;
  width: min(7.5rem, 39%);
}

.brand-panel--compact .brand-geometry {
  inset-block-start: -80%;
}

@keyframes brand-entry {
  from { opacity: 0; transform: translateY(10px); }
}

@keyframes artwork-entry {
  from { opacity: 0; transform: translateY(22px) scale(.97); }
}

@keyframes geometry-entry {
  from { transform: translate(9%, -6%) rotate(-8deg); }
}

@media (min-width: 1024px) {
  .brand-panel {
    justify-content: flex-start;
    padding-block: clamp(3rem, 11vh, 9rem) 0;
  }
  .brand-signature { width: min(85%, 33rem); }
  .brand-artwork {
    right: -5%;
    bottom: 0;
    width: min(48rem, 88%);
    max-height: 71svh;
    object-fit: contain;
    object-position: right bottom;
  }
  .brand-mark {
    right: -10%;
    bottom: -7%;
    width: 92%;
  }
  .brand-panel--compact {
    padding-block: clamp(2rem, 6vh, 4.5rem);
    padding-inline: clamp(1.75rem, 4vw, 4rem);
    gap: 2.5rem;
  }
  .brand-panel--compact .brand-signature { width: min(100%, 13rem); }
  .brand-panel--compact .brand-artwork {
    top: auto;
    right: -14%;
    bottom: 0;
    width: 120%;
    max-height: clamp(0rem, calc(100svh - 31rem), 29rem);
  }
  .brand-panel--compact .brand-mark {
    max-height: clamp(0rem, calc(100svh - 31rem), 26rem);
  }
}

@media (prefers-reduced-motion: reduce) {
  .brand-signature, .brand-geometry, .brand-artwork, .brand-mark { animation: none; }
}
</style>
