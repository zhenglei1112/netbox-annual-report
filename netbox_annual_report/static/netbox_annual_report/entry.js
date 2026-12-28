(async function(){
  const script=document.currentScript
  if(self!==top||window.annualMenuLoaded||!script)return
  const root=document.documentElement
  window.annualMenuLoaded=true
  let links
  try{
    const r=await fetch(script.dataset.endpoint,{cache:'no-store'})
    links=(await r.json()).links
  }catch{return}
  if(!links?.length)return
  const menus=Array.from(document.querySelectorAll('.dropdown-menu')).filter(m=>m.querySelector('a.dropdown-item[href$="/user/profile/"],a.dropdown-item[href$="/logout/"]'))
  for(const menu of menus){
    for(const item of links){
      const a=document.createElement('a')
      a.className='dropdown-item'
      a.href=item.url
      a.setAttribute('hx-boost','false')
      a.innerHTML='<i class="mdi mdi-creation me-2"></i>'
      a.append(item.year+' 年度报告'+(item.preview?'预览':''))
      menu.insertBefore(a,menu.querySelector('hr'))
    }
  }
  const active=links.find(item=>item.invite)
  const ModalCtor=window.Modal||window.bootstrap?.Modal
  if(!active||!ModalCtor||!menus.length||document.querySelector('.modal.show'))return
  if(document.hidden)await new Promise(resolve=>document.addEventListener('visibilitychange',resolve,{once:true}))
  if(document.querySelector('.modal.show')||document.activeElement?.matches('input,textarea,[contenteditable=true]'))return
  try{
    const r=await fetch(active.state,{method:'POST',headers:{'X-CSRFToken':window.CSRF_TOKEN},body:new URLSearchParams({action:'invite'})})
    if(!(await r.json()).show)return
  }catch{return}
  const modal=document.createElement('div')
  modal.className='modal fade'
  modal.id='annual-invite'
  modal.tabIndex=-1
  modal.setAttribute('aria-labelledby','annual-title')
  modal.innerHTML=`<div class="modal-dialog modal-fullscreen"><div class="modal-content border-0 rounded-0 text-center overflow-hidden">
    <div class="d-flex flex-column justify-content-center align-items-center min-vh-100 p-5 text-white position-relative" style="background:radial-gradient(ellipse at 80% 115%,#ffbc85,transparent 46%),linear-gradient(140deg,#081931,#114663)">
    <button type="button" class="btn-close btn-close-white position-absolute top-0 end-0 m-4" data-bs-dismiss="modal" aria-label="关闭"></button>
    <div class="fs-5" style="letter-spacing:.32em;color:#8defdb">${active.year} · 年度报告</div>
    <h1 class="display-5 fw-semibold mt-4 mb-3 text-white" id="annual-title">这一年，感谢有你</h1>
    <p class="fs-5 mb-5 text-white-50">每一次连接，都有你的光。</p>
    <a class="btn btn-light btn-lg px-5" hx-boost="false">开启我的年度回顾</a>
    <button class="btn btn-link text-white-50 d-block mx-auto mt-3 text-decoration-none" data-bs-dismiss="modal">稍后再看</button></div></div></div>`
  modal.querySelector('a').href=active.url
  document.body.append(modal)
  const m=new ModalCtor(modal)
  const stable=CSS.supports('scrollbar-gutter: stable') && root.scrollHeight>innerHeight && root.clientWidth<innerWidth
  const fixed=stable?Array.from(document.querySelectorAll('.sticky-top,.fixed-top,.fixed-bottom,.is-fixed'),el=>[el,el.style.paddingRight,el.style.marginRight]):[]
  const old=root.style.scrollbarGutter, padding=document.body.style.paddingRight
  if(stable){
    root.style.scrollbarGutter='stable'
    modal.style.scrollbarGutter='stable'
  }
  modal.addEventListener('hidden.bs.modal',()=>{
    if(stable)root.style.scrollbarGutter=old
    m.dispose();modal.remove()
  },{once:true})
  m.show()
  if(stable){
    document.body.style.paddingRight=padding
    for(const [el,p,m] of fixed){el.style.paddingRight=p;el.style.marginRight=m}
    modal.style.paddingRight='0'
  }
})()
