import { atom, read, update } from 'claude-code'
import type { Register, Timer } from 'claude-code'

import type { Kare } from '../types'
import { KARAKTERLER } from './karakterler'
import type { Karakter } from './karakterler'

// Claude çalışırken istemin üstünde piksel bir gece sahnesi: çatıda ekip karakteri yürür (Örümcek-Adam, Iron Man,
// Profesör X), üstünde ne yaptığını söyleyen balon. Çizim Raster ızgarasıdır; her hücre '▀' ile iki piksel taşır.
// Kare sayacı yalnız ana tur sürerken döner; $.ui.blit her karede hücreleri yeniden boyar.
const kare = atom({ plugin: 'canli-yildiz', key: 'kare' } as const, 0 as Kare)
const arac = atom({ plugin: 'canli-yildiz', key: 'arac' } as const, '')
const baslangic = atom({ plugin: 'canli-yildiz', key: 'baslangic' } as const, 0)

const ARALIK = 110                 // ms: kare süresi
const EN_UZUN = 30 * 60 * 1000     // saat en fazla bu kadar döner (unutulan tur)
const SATIR = 14                   // sahne yüksekliği: 14 terminal satırı = 28 piksel
const EN_GENIS = 90
const ZEMIN = 24                   // çatının üst pikseli
const YARIM_BLOK = 0x2580          // '▀': üst yarı ön renk, alt yarı arka renk

// araç → karakter ve balon yazısı
const ARAC: Record<string, [string, string]> = {
  Read: ['orumcek/arastirma-izci', 'dosya okuyor'], Grep: ['orumcek/arastirma-izci', 'iz sürüyor'],
  Glob: ['orumcek/arastirma-izci', 'dosya arıyor'], ToolSearch: ['orumcek/arastirma-izci', 'araç arıyor'],
  WebSearch: ['orumcek/sosyal-izci', "web'de arıyor"], WebFetch: ['orumcek/sosyal-izci', 'sayfa okuyor'],
  Edit: ['demir/yazilim-yz', 'kod düzenliyor'], Write: ['demir/yazilim-yz', 'dosya yazıyor'],
  NotebookEdit: ['demir/yazilim-yz', 'defter düzenliyor'],
  Bash: ['demir/mekanik-donanim', 'komut çalıştırıyor'], PowerShell: ['demir/mekanik-donanim', 'komut çalıştırıyor'],
  Agent: ['mansion/sef', 'ajan gönderiyor'], Skill: ['demir/sef', 'skill açıyor'],
}
const DUSUNEN: [string, string] = ['orumcek/sef', 'düşünüyor']

function secim(aracAdi: string): [string, string] {
  if (!aracAdi) return DUSUNEN
  return ARAC[aracAdi] ?? ['demir/sef', `${aracAdi} kullanıyor`]
}

// ---------------------------------------------------------------- sahne
const cozulmus = new Map<string, Uint8Array[]>()
function kareler(k: Karakter, ad: string): Uint8Array[] {
  let c = cozulmus.get(ad)
  if (!c) cozulmus.set(ad, (c = k.kareler.map(b => Uint8Array.fromBase64(b))))
  return c
}

const karis = (a: number, b: number, t: number) => {
  const k = (s: number) => Math.round(((a >> s) & 255) * (1 - t) + ((b >> s) & 255) * t)
  return (k(16) << 16) | (k(8) << 8) | k(0)
}
const hash = (n: number) => {
  let x = Math.imul(n, 2654435761) >>> 0
  x ^= x >>> 15
  return (Math.imul(x, 2246822519) >>> 0) / 4294967296
}

function arkaPlan(x: number, y: number, w: number, k: number): number {
  // ay
  const ax = w - 9, ay = 6
  const d = (x - ax) ** 2 + (y - ay) ** 2
  if (d <= 9) return d <= 4 && x < ax ? 0xfff4d0 : 0xe8dcae
  // çatı
  if (y >= ZEMIN) {
    if (y === ZEMIN) return 0x6b7088
    return (x + (y % 2) * 3) % 6 === 0 ? 0x2c2f3d : 0x3b3f52
  }
  // şehir silüeti: 4 piksellik bloklar, yükseklik hash'ten; pencereler ara ara yanıp söner
  const blok = Math.floor(x / 4)
  const tepe = 9 + Math.floor(hash(blok + 7) * 11)
  if (y >= tepe) {
    const pencere = x % 4 !== 0 && y % 3 === 1 && y < ZEMIN - 1
    if (pencere && hash(blok * 31 + y + Math.floor(k / 40) * (x % 3)) > 0.62) return 0xe8c35a
    return hash(blok) > 0.5 ? 0x1e2238 : 0x252a44
  }
  // yıldızlar (göz kırpar)
  if (y < tepe - 2 && hash(x * 97 + y * 13) > 0.985) return (k + x) % 9 < 6 ? 0xdfe6ff : 0x6f7aa8
  // gökyüzü
  return karis(0x070a1c, 0x1d2245, Math.min(1, y / 20))
}

function konum(w: number, cw: number, k: number): { x: number; sola: boolean } {
  const yol = Math.max(1, w - cw - 2)
  const adim = Math.floor(k / 2) % (yol * 2)
  return adim < yol ? { x: 1 + adim, sola: false } : { x: 1 + yol * 2 - adim, sola: true }
}

export function hucreler(w: number, k: number, adSecim: string): string {
  const kr = KARAKTERLER[adSecim]
  const pk = kareler(kr, adSecim)[Math.floor(k / 2) % kr.kareler.length]
  const { x: kx, sola } = konum(w, kr.w, k)
  const ky = ZEMIN - kr.h
  const piksel = (x: number, y: number) => {
    const cx = x - kx, cy = y - ky
    if (cx >= 0 && cx < kr.w && cy >= 0 && cy < kr.h) {
      const i = pk[cy * kr.w + (sola ? kr.w - 1 - cx : cx)]
      if (i) return kr.palet[i - 1]
    }
    return arkaPlan(x, y, w, k)
  }
  const sozcuk = new Uint32Array(w * SATIR * 3)
  for (let r = 0; r < SATIR; r++) {
    for (let x = 0; x < w; x++) {
      const o = (r * w + x) * 3
      sozcuk[o] = YARIM_BLOK
      sozcuk[o + 1] = piksel(x, r * 2)
      sozcuk[o + 2] = piksel(x, r * 2 + 1)
    }
  }
  return new Uint8Array(sozcuk.buffer).toBase64()
}

// ---------------------------------------------------------------- kancalar
export const register: Register = on => {
  let saat: Timer | null = null
  let durdur: Timer | null = null
  let site: { requestId: string; w: number } | null = null   // çizili Raster: blit buraya
  let karakter = DUSUNEN[0]

  const bitir = () => {
    saat?.cancel()
    durdur?.cancel()
    saat = durdur = null
  }

  on('turn.start', async ($, e, next) => {
    if (e.agentId === undefined) {   // yalnız ana tur; alt ajan turları saati yeniden kurmaz
      bitir()
      const simdi = await $.clock.now()
      await update($, baslangic, () => simdi)
      let k = 0
      saat = $.clock.every(ARALIK, () => {
        k = (k + 1) % 100000
        if (site) void $.ui.blit({ requestId: site.requestId, key: 'sahne', cells: hucreler(site.w, k, karakter) })
        if (k % 9 === 0) void update($, kare, () => k)   // balondaki süre ve konum saniyede bir tazelenir
      })
      durdur = $.clock.after(EN_UZUN, bitir)
    }

    return next(e)
  })

  on('turn.complete', async ($, e, next) => {
    if (e.agentId === undefined) {
      bitir()
      site = null
      await update($, arac, () => '')
    }

    return next(e)
  })

  on('tool.call', async ($, e, next) => {
    await update($, arac, () => e.tool)
    const sonuc = await next(e)
    await update($, arac, () => '')

    return sonuc
  }).catch(($, e, next) => next(e))   // kanca hata verirse araç çağrısı engellenmez

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (!e.props.isWorking || e.props.hasSurvey || e.surface !== 'terminal' || e.props.maxRows < SATIR + 2) {
      site = null
      return next(e)
    }
    const { Box, Text, Raster } = $.ui.resolve(e)
    const k = await read($, kare)
    const [ad, yazi] = secim(await read($, arac))
    karakter = ad
    const bas = await read($, baslangic)
    const gecen = bas ? Math.max(0, Math.round(((await $.clock.now()) - bas) / 1000)) : 0
    const w = Math.max(30, Math.min(EN_GENIS, e.props.bodyColumns))
    site = { requestId: e.requestId, w }
    const kr = KARAKTERLER[ad]
    const { x } = konum(w, kr.w, k)
    const balon = ` ${yazi}… ${gecen}s `
    const bosluk = Math.max(0, Math.min(w - balon.length, x + Math.floor(kr.w / 2) - 2))

    return (
      <Box flexDirection="column">
        <Text>
          {' '.repeat(bosluk)}
          <Text color="#1b1f3b" backgroundColor="#f0ead6" bold>{balon}</Text>
        </Text>
        <Raster key="sahne" columns={w} rows={SATIR} cells={hucreler(w, k, ad)} />
      </Box>
    )
  })
}
