// Dwie rzeczy w package.json, bez których strona się nie zbuduje:
// - webpack 5.112.2: od 5.113 nie przechodzi definicja `process.env.DEBUG` z redocusaurus,
// - browserslist: bez niej theme-mermaid szuka niezainstalowanego @mermaid-js/layout-elk.
import { existsSync } from 'node:fs';

const REPO = 'https://github.com/HubertOlszak/Wdzpd';

// Specyfikację tworzy `npm run openapi`. Bez niej można pisać dokumenty, ale CI wymaga prawdziwej.
const spec = process.env.CI || existsSync('openapi.yaml') ? 'openapi.yaml' : 'openapi-brak.yaml';

/** @type {import('@docusaurus/types').Config} */
export default {
  title: 'Wdzpd: dokumentacja',
  tagline: 'System do zarządzania wolontariatem i akcjami społecznymi',
  url: 'https://hubertolszak.github.io',
  baseUrl: '/Wdzpd/',
  trailingSlash: true,
  i18n: { defaultLocale: 'pl', locales: ['pl'] },

  // Martwy link ma zatrzymać budowanie, a z nim sprawdzenie w PR-ze.
  onBrokenLinks: 'throw',
  onBrokenAnchors: 'throw',
  onDuplicateRoutes: 'throw',
  markdown: {
    // Pliki .md to zwykły Markdown, taki jak na GitHubie: znaki `<` i `{` niczego nie psują.
    format: 'detect',
    mermaid: true,
    hooks: { onBrokenMarkdownLinks: 'throw', onBrokenMarkdownImages: 'throw' },
  },
  themes: ['@docusaurus/theme-mermaid'],
  clientModules: ['./diagramy.js'],

  presets: [
    [
      'classic',
      {
        docs: {
          routeBasePath: '/',
          sidebarPath: './sidebars.js',
          editUrl: `${REPO}/edit/main/zaliczenie/`,
          // Numery ADR-ów zostają w adresach.
          numberPrefixParser: false,
        },
        blog: false,
        pages: false,
        theme: { customCss: './custom.css' },
      },
    ],
    [
      'redocusaurus',
      {
        specs: [{ id: 'api', spec, route: '/api/specyfikacja/' }],
        theme: { primaryColor: '#1f6f8b', primaryColorDark: '#6cc3de' },
      },
    ],
  ],

  themeConfig: {
    colorMode: { respectPrefersColorScheme: true },
    navbar: {
      title: 'Wdzpd: dokumentacja',
      items: [
        { to: '/api/przewodnik/', label: 'Przewodnik po API', position: 'left' },
        { to: '/api/specyfikacja/', label: 'Specyfikacja API', position: 'left' },
        { href: REPO, label: 'GitHub', position: 'right' },
      ],
    },
    // Naturalny rozmiar w SVG; dopasowanie do kolumny i powiększanie są w custom.css i diagramy.js.
    mermaid: {
      options: {
        er: { useMaxWidth: false },
        flowchart: { useMaxWidth: false },
        sequence: { useMaxWidth: false },
      },
    },
  },
};
