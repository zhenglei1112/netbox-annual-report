(()=>{
 const $=id=>document.getElementById(id),d=JSON.parse($('annual-data').textContent),sheet=$('sheet'),ar=$('ar')
 const elem=(tag,cls,text,parent)=>{let n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;if(parent)parent.append(n);return n}
 const button=(p,t,fn,cls='')=>{const b=elem('button',cls,t,p);b.onclick=fn;return b}
 const find=k=>d.parts.find(p=>p.kind===k)?.metrics||{}
 const s=d.stats, days=Object.keys(d.days),fault=find('fault'),cut=find('cut'),weekly=find('weekly')
 const slides=[]
 function add(key,kicker,title,body,value,unit){slides.push({key,kicker,title,body,value,unit})}
 add('cover',d.year+'   /   个人年度报告',d.theme,'每一次连接，都有你的光。')
 add('intro','初见','你好，'+d.name,d.joined.replaceAll('-','.')+'，你的账号加入了 NetBox。\n'+(d.joined.startsWith(String(d.year))?'这一年，我们第一次相遇。':'又一年，我们在这里相聚。'))
 if(days.length)add('days','个人足迹','时间有了光的刻度','在可核实的记录里，这些日子有你的足迹。\n最长连续记录为 '+s['最长连续天数']+' 天。',days.length,'天')
 if(s['夜间变更日'])add('night','城市入夜','星光下的记录','在 22:00 至次日 06:00 之间，\n你的账号在这些日期留下了变更记录。',s['夜间变更日'],'天')
 if(fault['关联故障'])add('fault','网络守护','与你相关的故障','按值守、线路主管和运维主管去重统计。\n'+['值守人员','线路主管','运维主管'].filter(k=>fault[k]).map(k=>k+' '+fault[k]+' 起').join('  ·  '),fault['关联故障'],'起')
 if(cut['关联任务'])add('cut','光路割接','每一次切换之前','你登记了 '+(cut['登记任务']||0)+' 项任务，担任主管的割接有 '+(cut['主管关联实施']||0)+' 项开始实施。'+(cut['未超时']?'\n其中 '+cut['未超时']+' 项记录为未超时。':''),cut['关联任务'],'项')
 const firstMetric=p=>Object.entries(p.metrics||{})[0]
 const work=d.parts.filter(p=>!['cut','fault'].includes(p.kind)).map(p=>{const pair=firstMetric(p);return pair?p.title+'  ·  '+pair[0]+' '+pair[1]:''}).filter(Boolean)
 if(work.length||s['变更请求'])add('work','工作印记','日常，也值得记录',work.slice(0,3).join('\n')||(s['涉及对象']+' 个对象，留下了你维护的痕迹。'),weekly['周报周数']||s['变更请求']||undefined,weekly['周报周数']?'周有周报':'次变更请求')
 const worldLines=d.platform.slice(0,3).map(p=>{const pair=firstMetric(p);if(!pair)return '';const [k,v]=pair;return p.title===k?k+'  '+v:p.title+'  ·  '+k+' '+v}).filter(Boolean)
 if(worldLines.length)add('world','平台年度成果','微光汇聚成网',worldLines.join('\n'))
 add('badge','你的年度称号',d.badge,({'连接筑造师':'每一笔细致的维护，都让连接更清晰。','网络守护者':'每一条故障记录，都见证着网络的变化。','时光记录官':'你把寻常的日子，写成了有迹可循的故事。','星夜守望者':'星空下的记录，也是这一年独特的印记。','光路领航员':'光路的每一次切换，都有细致的准备。','协作先锋':'从一个节点到下一个节点，协作让工作继续向前。','初见微光':'很高兴，在这一年与你相遇。'})[d.badge]||'每个人的足迹不同，感谢你与我们同行。')
 add('end','新程  /  '+(d.year+1),'下一程，继续同行',d.name+'，谢谢你。\n愿新的一年，每一次出发都有回响。')
 let index=0, overview=false,queue=Promise.resolve(),locked=0
 const order=['cover','intro','days','night','fault','cut','work','world','badge','end']
 let resume=slides.findIndex(x=>x.key===d.chapter)
 if(resume<0&&d.chapter)resume=slides.findIndex(x=>order.indexOf(x.key)>order.indexOf(d.chapter))
 $('ar-year').textContent=d.year+(d.preview?' · 预览':'')+(d.demo?' · 示例':'')
 function save(key){
   if(d.preview||d.demo)return
   queue=queue.then(async()=>{
    const r=await fetch(d.state,{method:'POST',headers:{'X-CSRFToken':window.CSRF_TOKEN},body:new URLSearchParams({chapter:key}),keepalive:true})
    if(!r.ok||r.redirected)throw Error()
   }).catch(()=>{
    const container=$('django-messages'),tpl=$('ar-error'),ToastCtor=window.Toast||window.bootstrap?.Toast
    if(!container||!tpl?.content?.firstElementChild)return
    const n=tpl.content.firstElementChild.cloneNode(true)
    container.append(n)
    ToastCtor?.getOrCreateInstance(n)?.show()
   })
 }
 function go(i,store=true){
   index=Math.max(0,Math.min(i,slides.length-1))
   const a=slides[index]
   overview=false;ar.classList.remove('overview');$('summary').textContent='数据总览'
   sheet.replaceChildren();sheet.scrollTop=0
   const block=elem('div','ar-copy',undefined,sheet)
   elem('div','over',a.kicker,block)
   elem(index?'h2':'h1','',a.title,block)
   if(a.value!==undefined){const v=elem('div','ar-num',a.value,block);elem('small','',a.unit,v)}
   elem('p','',a.body,block)
   if(a.key==='badge'){const tags=elem('div','tags',undefined,block);d.tags.forEach(t=>elem('span','',t,tags))}
   const actions=elem('div','actions',undefined,block)
   if(!index){
     const continuing=resume>0&&!d.completed
     button(actions,(d.completed?'重温年度故事':continuing?'继续回顾':'开启年度回顾')+'   →',()=>go(continuing?resume:1),'primary')
     if(continuing)button(actions,'从头开始',()=>go(1))
     if(continuing)elem('p','smallprint','上次停留在「'+slides[resume].kicker+'」',block)
   }else if(a.key==='end'){
     button(actions,'查看数据总览',dashboard,'primary');button(actions,'重新播放',()=>go(1))
   }
   if(index&&store){resume=index;d.completed=d.completed||a.key==='end';save(a.key)}
   $('position').textContent=String(index+1).padStart(2,'0')+' / '+String(slides.length).padStart(2,'0')
   $('prev').disabled=!index;$('next').disabled=index===slides.length-1
   Array.from($('dots').children).forEach((el,j)=>el.classList.toggle('on',j===index))
   window.annualScene(a.key)
 }
 function panel(parent,title,metrics){
    const el=elem('div','panel',undefined,parent)
    elem('h3','',title,el)
    for(const [k,v] of Object.entries(metrics)){const row=elem('div','row-pair',undefined,el);elem('span','',k,row);elem('b','',v,row)}
 }
 function dashboard(){
    overview=true;ar.classList.add('overview');$('summary').textContent='返回年度故事'
    sheet.replaceChildren();sheet.scrollTop=0
    const dash=elem('div','dash',undefined,sheet)
    elem('h2','',d.year+' · '+d.name+'的年度总览',dash)
    elem('p','',(d.sealed?'已定稿':'数据截至 '+d.asof+' 北京时间')+'   /   '+d.badge,dash)
    elem('h3','','个人足迹',dash)
    const p=elem('div','panel',undefined,dash)
    const bars=elem('div','bars',undefined,p)
    d.months.forEach((v,i)=>{const slot=elem('span','',v||'·',bars);elem('i','',undefined,slot).style.height=(v*2+2)+'px';elem('span','',i+1+'月',slot)})
    const text=elem('p','',days.length?'亮点代表有可核实操作的日期，暗格表示暂无可见记录。':'本年度暂无可核实的个人操作日期。',p)
    const heat=elem('div','heat',undefined,elem('div','scroll',undefined,p))
    const date=new Date(Date.UTC(d.year,0,1))
    for(let i=0;i<(date.getUTCDay()+6)%7;i++)elem('span','',undefined,heat)
    while(date.getUTCFullYear()===d.year){
      const key=date.toISOString().slice(0,10),on=d.days[key]
      const note=key+(on?' · 有操作记录':' · 暂无可见记录')
      const b=button(heat,'',()=>text.textContent=note,on?'hit':'');b.title=note;b.setAttribute('aria-label',note)
      b.onfocus=()=>text.textContent=note
      date.setUTCDate(date.getUTCDate()+1)
    }
    const group=elem('div','grid',undefined,dash);group.style.marginTop='14px'
    panel(group,'已记录的操作',s)
    if(Object.keys(d.modules).length)panel(group,'涉及对象',d.modules)
    for(const [title,parts] of [['个人工作',d.parts],['平台年度成果',d.platform]]){
      if(!parts.length)continue
      elem('h3','',title,dash)
      const grid=elem('div','grid',undefined,dash)
      for(const part of parts){
        const rows={...part.metrics}
        if(part.bounds?.length)rows[part.kind==='contract'?'合同期范围':'记录日期范围']=part.bounds.join(' 至 ')
        panel(grid,part.title,rows)
      }
    }
    if(d.parts.concat(d.platform).some(p=>p.kind==='cut'))elem('p','','割接完成比例按已填写的效果计算，超时率按已判定的任务计算。',dash)
    if(d.parts.concat(d.platform).some(p=>p.kind==='fault'))elem('p','','光缆劣化、抖动单列。专项中断排除挂起和计划性整治，平均恢复历时仅统计已恢复事件。',dash)
    if(d.coverage)elem('p','',d.coverage,dash)
    button(dash,'继续年度故事',back,'primary')
 }
 function back(){go(index||(!d.completed&&resume>0?resume:0),false)}
 if(d.demo)$('close-ar').setAttribute('aria-label','重置演示')
 function move(step){if(!overview&&index+step>=0&&index+step<slides.length)go(index+step)}
 $('summary').onclick=()=>overview?back():dashboard()
 $('prev').onclick=()=>move(-1);$('next').onclick=()=>move(1)
 slides.forEach((a,i)=>{let b=button($('dots'),'',()=>go(i));b.title=a.kicker;b.setAttribute('aria-label',a.kicker)})
 window.addEventListener('keydown',e=>{
   if(e.key==='Escape'&&overview)back()
   if(overview||e.altKey||e.ctrlKey||e.metaKey)return
   if(['ArrowRight','ArrowDown','ArrowLeft','ArrowUp'].includes(e.key)){e.preventDefault();move(['ArrowRight','ArrowDown'].includes(e.key)?1:-1)}
 })
 function scrollable(dir){return dir>0?sheet.scrollHeight-sheet.scrollTop>sheet.clientHeight+2:sheet.scrollTop>2}
 sheet.addEventListener('wheel',e=>{if(!overview&&!e.ctrlKey&&!scrollable(e.deltaY)&&Math.abs(e.deltaY)>12&&Date.now()>locked){locked=Date.now()+750;move(Math.sign(e.deltaY))}},{passive:true})
 let anchor
 sheet.addEventListener('touchstart',e=>{anchor=e.touches[0].clientY},{passive:true})
 sheet.addEventListener('touchend',e=>{let dy=anchor-e.changedTouches[0].clientY;if(!overview&&Math.abs(dy)>65&&sheet.scrollHeight<=sheet.clientHeight+2)move(Math.sign(dy))})
 window.addEventListener('pageshow',e=>{if(e.persisted&&!d.demo)location.reload()})
 go(0)
})()
