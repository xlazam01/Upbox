// SPDX-License-Identifier: CC-BY-SA-4.0
import starlight from '@astrojs/starlight';
import { defineConfig } from 'astro/config';

export default defineConfig({
  site: 'https://xlazam01.github.io',
  base: '/Upbox',
  trailingSlash: 'always',
  integrations: [
    starlight({
      title: 'UpBox',
      description: 'An open power and control box for astrophotography.',
      social: [{ icon: 'github', label: 'GitHub', href: 'https://github.com/xlazam01/Upbox' }],
      customCss: ['./src/styles/theme.css'],
      editLink: { baseUrl: 'https://github.com/xlazam01/Upbox/edit/main/docs/site/' },
      sidebar: [
        { label: 'Overview', items: ['overview', 'overview/connectors', 'overview/limits', 'overview/not-yet'] },
        { label: 'Use it', items: ['use/dew-heating'] },
        { label: 'How it behaves', items: ['behaviour/input-current'] },
        { label: 'Technical', items: ['technical', 'technical/settings', 'technical/error-codes'] },
      ],
    }),
  ],
});
