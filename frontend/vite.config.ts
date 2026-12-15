import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'node:path'

export default defineConfig({
  plugins: [vue()],
  define: {
    'process.env.NODE_ENV': JSON.stringify('production'),
    __VUE_OPTIONS_API__: 'true',
    __VUE_PROD_DEVTOOLS__: 'false',
    __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: 'false'
  },
  build: {
    target: 'es2020',
    outDir: resolve(__dirname, '../webui'),
    emptyOutDir: true,
    cssCodeSplit: false,
    cssFileName: 'chat-view',
    lib: {
      entry: resolve(__dirname, 'src/mount.ts'),
      name: 'WhaleChatView',
      formats: ['iife'],
      fileName: () => 'chat-view.js'
    },
    rollupOptions: {
      output: {
        assetFileNames: asset => asset.name && asset.name.endsWith('.css')
          ? 'chat-view.css'
          : '[name][extname]'
      }
    }
  }
})
