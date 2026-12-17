import DefaultTheme from 'vitepress/theme'
import type { Theme } from 'vitepress'
import redirects from '../redirects.json'
import { normalizeBase, normalizePath, toRedirectPath } from '../path-utils'
import ThemeLayout from './ThemeLayout.vue'
import SqlfluffDemo from './components/home/SqlfluffDemo.vue'

// Imported after the default theme so the shared token mapping wins on cascade.
import './design-adapter.css'
import './params-table.css'
import './demo.css'

export default {
    extends: DefaultTheme,
    Layout: ThemeLayout,
    enhanceApp({ app, router, siteData }) {
        app.component('SqlfluffDemo', SqlfluffDemo)

        // Only run in browser
        if (typeof window === 'undefined') return

        const docsBase = normalizeBase(siteData.value.base)

        // Handle redirects on route change
        router.onBeforeRouteChange = (to) => {
            const cleanPath = normalizePath(to, docsBase)

            // Check if redirect exists
            const redirectMap = redirects as Record<string, string>
            if (redirectMap[cleanPath]) {
                window.location.href = toRedirectPath(redirectMap[cleanPath], docsBase)
                return false // Cancel default navigation
            }
        }
    }
} satisfies Theme
