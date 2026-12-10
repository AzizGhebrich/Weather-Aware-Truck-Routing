import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [react()],
  server: {
    // Forward API calls to Django during development (no CORS setup needed).
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
});
