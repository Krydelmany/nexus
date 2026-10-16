import { defineConfig } from 'vitest/config'

export default defineConfig({
  test: {
    environment: 'node',
    css: {
      include: [/widget-studio\.css(?:$|\?)/, /index\.css(?:$|\?)/, /chat\.css(?:$|\?)/, /preview-frame\.css(?:$|\?)/],
    },
  },
})
