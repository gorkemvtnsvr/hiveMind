import { expect, test } from 'claude-code/testing'

import { hucreler } from './register'

const BAND = (isWorking: boolean) =>
  ({
    plugin: 'canli-yildiz', component: 'AbovePrompt', surface: 'terminal',
    props: { hasSurvey: false, isWorking, maxRows: 24, bodyColumns: 80, scroll: { offset: 0, bodyRows: 24 }, view: {} },
  }) as const

test('çalışırken balon ve sahne çizilir, boştayken hiçbir şey', async ($, on) => {
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)
    return <Text>motor</Text>
  })
  let ui = await $.ui.mount(BAND(true))
  expect((await ui.find({ type: 'Text', text: /düşünüyor/ }))?.text).toContain('düşünüyor…')
  await ui.unmount()

  ui = await $.ui.mount(BAND(false))
  expect((await ui.find({ type: 'Text', text: /motor/ }))?.text).toBe('motor')
  await ui.unmount()
})

test('her karakter her karede 80 x 14 hücre üretir', () => {
  for (const ad of ['orumcek/sef', 'orumcek/arastirma-izci', 'demir/mekanik-donanim', 'mansion/sef']) {
    for (const k of [0, 7, 33]) {
      const bayt = Uint8Array.fromBase64(hucreler(80, k, ad))
      expect(bayt.length).toBe(80 * 14 * 12)
    }
  }
  // önizleme: aşağıdaki satırları Hive Mind PNG'ye çevirip bakar
  for (const [ad, k] of [['orumcek/sef', 10], ['demir/mekanik-donanim', 60], ['mansion/sef', 130]] as const) {
    console.log(`ONIZLEME ${ad} ${hucreler(80, k, ad)}`)
  }
})
