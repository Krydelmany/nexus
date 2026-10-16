import { defineConfig } from 'vitest/config'

export default defineConfig({
  test: {
    // Só a folha da aura devolve CSS real: o teste confere suas regras (movimento, máscara, fallback).
    css: { include: [/aura\.css(?:$|\?)/] },
    environment: 'node',
  },
})
