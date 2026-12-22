// The complete examples and instructions remain visible without JavaScript.
const slider = document.querySelector('#slice-id')
if (slider) {
  const plate = slider.closest('.phantom')
  const renderSample = () => {
    const index = slider.valueAsNumber - 1
    plate.querySelector('.target').style.backgroundPositionX = (index / 8 * 100) + '%'
    plate.querySelector('output').value = slider.value
  }
  slider.addEventListener('input', renderSample)
  slider.closest('label').hidden = false
  renderSample()
}

for (const group of document.querySelectorAll('[data-switch]')) {
  const selector = group.querySelector('[role="tablist"]')
  const tabs = Array.from(selector.querySelectorAll('[role="tab"]'))
  const panels = Array.from(group.querySelectorAll('[data-panel]'))

  function select(index) {
    for (const [i, tab] of tabs.entries()) {
      tab.setAttribute('aria-selected', String(i === index))
      tab.tabIndex = i === index ? 0 : -1
      panels[i].hidden = i !== index
    }
  }

  for (const [index, tab] of tabs.entries()) {
    panels[index].setAttribute('role', 'tabpanel')
    panels[index].setAttribute('aria-labelledby', tab.id)
    panels[index].tabIndex = 0
    tab.addEventListener('click', () => select(index))
    tab.addEventListener('keydown', event => {
      const next = {
        ArrowLeft: (index + tabs.length - 1) % tabs.length,
        ArrowRight: (index + 1) % tabs.length,
        Home: 0,
        End: tabs.length - 1,
      }[event.key]
      if (!Number.isInteger(next)) return
      event.preventDefault()
      select(next)
      tabs[next].focus()
    })
  }
  select(0)
  selector.hidden = false
}

for (const button of document.querySelectorAll('.copy')) {
  if (!navigator.clipboard?.writeText) continue
  const code = button.parentElement.querySelector('code')
  const message = button.parentElement.querySelector('[role="status"]')
  let timer
  button.hidden = false
  button.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(code.textContent)
      message.textContent = document.body.dataset.copied
    } catch {
      const selection = window.getSelection()
      selection?.selectAllChildren(code)
      message.textContent = document.body.dataset.failure
    }
    clearTimeout(timer)
    timer = setTimeout(() => { message.textContent = '' }, 2200)
  })
}
