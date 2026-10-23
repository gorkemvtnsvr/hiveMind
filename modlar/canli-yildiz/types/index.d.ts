export type Kare = number

declare module 'claude-code' {
  interface PluginState {
    'canli-yildiz': { kare: Kare; arac: string; baslangic: number }
  }
}
