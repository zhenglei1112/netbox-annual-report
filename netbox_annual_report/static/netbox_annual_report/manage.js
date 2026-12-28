(()=>{
  const q = s => document.querySelector(s)
  const box = q('#ar-confirm')
  const ModalCtor = window.Modal || window.bootstrap?.Modal
  if (!box || box.dataset.bound || !ModalCtor) return
  box.dataset.bound = 'yes'

  const search = q('#ar-search')
  if (search) {
    search.oninput = () => {
      const kw = search.value.toLowerCase()
      document.querySelectorAll('.ar-users label').forEach(l => {
        l.hidden = !l.textContent.toLowerCase().includes(kw)
      })
    }
  }

  if (location.hash === '#annual-jobs') {
    q('[data-bs-target="#annual-jobs"]')?.click()
  }

  const m = new ModalCtor(box)
  const yes = q('#ar-yes')
  for (const f of document.querySelectorAll('form[data-confirm]')) {
    f.onsubmit = ev => {
      ev.preventDefault()
      const action = f.dataset.confirm
      const danger = f.hasAttribute('data-danger')
      q('#ar-heading').textContent = action
      box.querySelector('.modal-body').textContent = danger
        ? (f.querySelector('label')?.textContent || '确认执行此操作？')
        : '确认' + action + '？'
      yes.disabled = false
      yes.className = danger ? 'btn btn-danger' : 'btn btn-primary'
      yes.textContent = action
      yes.onclick = () => {
        yes.disabled = true
        f.submit()
      }
      m.show()
    }
  }
})()
