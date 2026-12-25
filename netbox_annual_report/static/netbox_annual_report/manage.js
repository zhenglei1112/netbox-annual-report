(()=>{
const q=s=>document.querySelector(s), box=q('#ar-confirm')
if(!box||box.dataset.bound)return
box.dataset.bound='yes'
const search=q('#ar-search')
search.oninput=()=>document.querySelectorAll('.ar-users label').forEach(l=>l.hidden=!l.textContent.toLowerCase().includes(search.value.toLowerCase()))
if(location.hash==='#annual-jobs')q('[data-bs-target="#annual-jobs"]').click()
const m=new window.Modal(box), yes=q('#ar-yes')
for(const f of document.querySelectorAll('form[data-confirm]'))f.onsubmit=ev=>{
 ev.preventDefault()
 const action=f.dataset.confirm,danger=f.hasAttribute('data-danger')
 q('#ar-heading').textContent=action
 box.querySelector('.modal-body').textContent=danger?f.querySelector('label').textContent:'确认'+action+'？'
 yes.className=danger?'btn btn-danger':'btn btn-primary'
 yes.textContent=action
 yes.onclick=()=>{yes.disabled=true;f.submit()}
 m.show()
}
})()
