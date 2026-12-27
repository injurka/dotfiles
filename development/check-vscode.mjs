// Compare only the saved settings. Never echo values or invalid JSONC from a live profile.
const config = process.argv[2] || process.env.XDG_CONFIG_HOME || `${process.env.HOME}/.config`
const read = async file => Bun.JSONC.parse(await file.text())

for (const name of ['settings', 'keybindings']) {
  const local = Bun.file(`${config}/Code/User/${name}.json`)
  if (!local.size) continue
  try {
    const saved = await read(Bun.file(new URL(`./vscode/${name}.json`, import.meta.url)))
    const live = await read(local)
    if (name === 'settings') {
      if (!live || typeof live !== 'object' || Array.isArray(live)) throw new TypeError()
      const keys = Object.keys(saved).filter(key => !Bun.deepEquals(saved[key], live[key]))
      if (keys.length) console.log(`Отличаются настройки VS Code (${keys.length}): ${keys.join(', ')}`)
    } else {
      if (!Array.isArray(live)) throw new TypeError()
      if (!Bun.deepEquals(saved, live)) console.log('Отличаются сочетания клавиш VS Code')
    }
  } catch {
    console.error(`Не удалось сравнить ${name}.json. Проверь доступность файла и формат JSONC.`)
    process.exitCode = 1
  }
}
