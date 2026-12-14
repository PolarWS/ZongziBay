import { enableAutoUnmount, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { h } from 'vue'
import SearchResultRow from '../SearchResultRow.vue'

enableAutoUnmount(afterEach)

describe('SearchResultRow', () => {
  it('点击标题或结果行各打开一次详情', async () => {
    const wrapper = mount(SearchResultRow, { props: { title: '示例资源' } })
    const title = wrapper.get('button')
    expect(title.text()).toBe('示例资源')

    await title.trigger('click')
    expect(wrapper.emitted('open')).toHaveLength(1)

    await wrapper.get('li').trigger('click')
    expect(wrapper.emitted('open')).toHaveLength(2)
  })

  it('点击磁力解析操作时只执行该操作', async () => {
    const parseMagnet = vi.fn()
    const wrapper = mount(SearchResultRow, {
      props: { title: '示例资源' },
      slots: {
        actions: () => h('button', { 'data-test': 'parse-magnet', onClick: parseMagnet }, '解析磁力'),
      },
    })

    await wrapper.get('[data-test="parse-magnet"]').trigger('click')

    expect(parseMagnet).toHaveBeenCalledOnce()
    expect(wrapper.emitted('open')).toBeUndefined()
  })
})
