import { enableAutoUnmount, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import BangumiPoster from '../BangumiPoster.vue'

enableAutoUnmount(afterEach)

const coverPath = 'ab/cd/321_cover.png'
const original = `https://lain.bgm.tv/pic/cover/l/${coverPath}`

describe('BangumiPoster', () => {
  it('为 Bangumi 原图生成普通和高分屏海报地址', () => {
    const wrapper = mount(BangumiPoster, { props: { image: original } })
    const image = wrapper.get('img')

    expect(image.attributes('src')).toBe(`/api/v1/bangumi/poster/320/${coverPath}`)
    expect(image.attributes('srcset')).toBe(
      `/api/v1/bangumi/poster/320/${coverPath} 1x, /api/v1/bangumi/poster/640/${coverPath} 2x`,
    )
  })

  it('缩略图失败时尝试原图，原图失败后显示占位', async () => {
    const wrapper = mount(BangumiPoster, { props: { image: original } })
    await wrapper.get('img').trigger('error')

    const fallback = wrapper.get('img')
    expect(fallback.attributes('src')).toBe(original)
    expect(fallback.attributes('srcset')).toBeUndefined()

    await fallback.trigger('error')
    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.text()).toBe('无海报')
  })

  it('保留其他来源的海报地址', () => {
    const image = 'https://example.com/cover.png'
    const wrapper = mount(BangumiPoster, { props: { image } })

    expect(wrapper.get('img').attributes('src')).toBe(image)
    expect(wrapper.get('img').attributes('srcset')).toBeUndefined()
  })

  it('没有海报时直接显示占位', () => {
    const wrapper = mount(BangumiPoster, { props: { image: null } })

    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.text()).toBe('无海报')
  })
})
