import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', 'VITE_')
  const unsafe = Object.keys(env).some(name => /(?:SECRET|PASSWORD|SERVICE_ROLE|DATABASE_URL|PRIVATE_KEY|ACCESS_TOKEN)/i.test(name))
  const key = env.VITE_SUPABASE_PUBLISHABLE_KEY
  if (unsafe || (key && !key.startsWith('sb_publishable_'))) {
    throw new Error('Only public frontend configuration and a Supabase publishable key are permitted.')
  }
  return {
    plugins: [react(), tailwindcss()],
    server: { host: 'localhost' },
    build: {
      rolldownOptions: {
        output: {
          codeSplitting: {
            groups: [
              { name: 'supabase-auth', test: /[\\/]node_modules[\\/]@supabase[\\/]/ },
              { name: 'react-runtime', test: /[\\/]node_modules[\\/](react|react-dom|scheduler)[\\/]/ },
              { name: 'ui-libraries', test: /[\\/]node_modules[\\/](@radix-ui|@tanstack)[\\/]/ },
            ],
          },
        },
      },
    },
  }
})
