// The parts every page shares: the style menu and the two header menus. An exported function,
// not import side effects: the root package.json says `"sideEffects": false`, so the bundler
// would drop a bare `import './chrome'`.

/** Wires the style menu and closes the header menus on an outside click or Escape. */
export function chrome(): void {
  // The style menu: the choice lives on <html> and in this browser only.
  const THEME_KEY = 'llmmend-theme'
  const choices = [...document.querySelectorAll<HTMLButtonElement>('[data-theme-choice]')]
  const showTheme = () => {
    const current = document.documentElement.dataset.theme ?? 'claude'
    for (const choice of choices)
      choice.setAttribute('aria-pressed', String(choice.dataset.themeChoice === current))
  }
  for (const choice of choices)
    choice.addEventListener('click', () => {
      document.documentElement.dataset.theme = choice.dataset.themeChoice!
      try {
        localStorage.setItem(THEME_KEY, choice.dataset.themeChoice!)
      } catch {
        // Storage blocked (private mode): the style still applies to this page.
      }
      showTheme()
      choice.closest('details')!.open = false
    })
  showTheme()

  // Menus close on a click elsewhere and on Escape, like other dropdowns.
  const menus = [...document.querySelectorAll<HTMLDetailsElement>('details.menu')]
  document.addEventListener('click', (event) => {
    for (const menu of menus) if (!menu.contains(event.target as Node)) menu.open = false
  })
  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return
    for (const menu of menus)
      if (menu.open) {
        menu.open = false
        menu.querySelector('summary')!.focus()
      }
  })
}
