(()=>{
  const q = s => document.querySelector(s)
  const root = q('#annual-admin')
  if (!root || root.dataset.bound) return
  root.dataset.bound = 'yes'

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

  const box = q('#ar-confirm')
  const yes = q('#ar-yes')
  const ModalCtor = window.Modal || window.bootstrap?.Modal
  let m = null
  if (box && yes && ModalCtor) {
    try {
      m = new ModalCtor(box)
    } catch (_) {
      m = null
    }
  }

  const forms = document.querySelectorAll('form[data-confirm]')
  if (!m) {
    for (const f of forms) {
      f.onsubmit = ev => ev.preventDefault()
      f.querySelectorAll('button, input[type="submit"]').forEach(btn => {
        btn.disabled = true
      })
    }
    return
  }

  for (const f of forms) {
    f.querySelectorAll('button[data-confirm-btn]').forEach(btn => {
      if (!btn.closest('fieldset[disabled]')) {
        btn.disabled = false
      }
    })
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
        const flag = f.querySelector('input[name="confirmed"]')
        if (flag) flag.value = '1'
        f.submit()
      }
      m.show()
    }
  }
})()
