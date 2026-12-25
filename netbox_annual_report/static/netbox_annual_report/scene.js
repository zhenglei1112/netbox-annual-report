// Procedural skyline, water reflections and light paths. No remote assets.
(()=>{
 const c=document.getElementById('scene'),g=c.getContext('2d'), bg=document.createElement('canvas'),b=bg.getContext('2d')
 let w,h,x,y,r,id='intro',frame,seed
 const reduced=matchMedia('(prefers-reduced-motion: reduce)')
 const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296)
 const dot=(ctx,x,y,r,col)=>{ctx.fillStyle=col;ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fill()}
 const grad=(ctx,...args)=>ctx.createLinearGradient(...args)
 function glow(ctx,x,y,r,col){let a=ctx.createRadialGradient(x,y,0,x,y,r);a.addColorStop(0,col);a.addColorStop(1,'transparent');ctx.fillStyle=a;ctx.fillRect(x-r,y-r,2*r,2*r)}
 function paint(){
  seed=231
  const mob=w<760, dawn=id==='end'||id==='badge', night=id==='night'
  x=w*(mob?.67:.746);y=h*(mob?.744:.67);r=Math.min(w*(mob?.156:.096),h*.16)
  const sky=grad(b,0,0,0,y+2)
  sky.addColorStop(0,night?'#02091d':'#06192e');sky.addColorStop(.46,dawn?'#4d6385':'#103858')
  sky.addColorStop(.79,night?'#145273':dawn?'#d68071':'#397790');sky.addColorStop(1,night?'#488da0':'#ffb97c')
  b.fillStyle=sky;b.fillRect(0,0,w,y+2)
  for(let i=0;i<460;i++){dot(b,rand()*w,rand()*y,rand()**4*1.28+.23,'rgba(211,244,255,'+(rand()*.65)+')')}
  glow(b,x,y,r*3.2,night?'#65efe788':'#ffab62e8')
  const cy=y-r*(night?1.85:.64)
  const sun=grad(b,x,cy-r,x,cy+r);sun.addColorStop(0,night?'#ebfaff':'#fff8c8');sun.addColorStop(1,night?'#b3e7fc':'#ff9551')
  dot(b,x,cy,night?r*.42:r,sun)
  for(let j=0;j<3;j++){
    b.beginPath();b.moveTo(0,y)
    for(let i=0;i<=w+4;i+=4){
      const z=.5+.18*Math.sin(i*.012+j)+.06*Math.cos(i*.043+j)+rand()*.046
      b.lineTo(i,y-(3-j)*r*.46*z*(.18+Math.min(1,Math.abs(i-x)/w*4)))
    }
    b.lineTo(w,y+2);b.lineTo(0,y+2);b.fillStyle=['#29496588','#1b3b52bd','#102d44'][j];b.fill()
  }
  for(let j=0;j<2;j++){
   for(let i=0;i<w;){
    const width=5+rand()*r*.19, a=1-Math.min(1,Math.abs(i-x)/w*3), height=(.15+rand()**3)*(.2+a*.75)*r*(j?.64:1)
    b.fillStyle=j?'#0a2033':'#1c3d52';b.fillRect(i,y-height,width,height+3)
    if(height>r*.64){b.fillRect(i+width*.48,y-height-r*.19,1,r*.2);dot(b,i+width*.48,y-height-r*.19,1,'#ffd699')}
    for(let l=3;l<width-1;l+=4)for(let k=4;k<height;k+=5)if(rand()>.74){
      b.fillStyle=rand()>.4?'#ffc979b0':'#a6f7f8aa';b.fillRect(i+l,y-k,1.5,2)
    }
    i+=width+rand()*3
   }
  }
  const sea=grad(b,0,y,0,h);sea.addColorStop(0,'#184363');sea.addColorStop(1,'#041122')
  b.fillStyle=sea;b.fillRect(0,y,w,h-y)
  for(let i=0;i<1800;i++){
    const d=rand(), px=rand()*w
    b.fillStyle=Math.abs(px-x)<rand()*r*(1+d)?'#ffc48768':'#97dcef33'
    b.globalAlpha=(1-d)*rand();b.fillRect(px,y+(h-y)*d*d,rand()*25+2,1+d)
  }
  b.globalAlpha=1
  const shade=mob?grad(b,0,0,0,y):grad(b,0,0,w,0)
  shade.addColorStop(0,'#05162af5');shade.addColorStop(mob?.54:.32,'#071c31df');shade.addColorStop(mob?.89:.69,'#071c3100')
  b.fillStyle=shade;b.fillRect(0,0,w,h)
  const edge=grad(b,0,h*.76,0,h);edge.addColorStop(0,'transparent');edge.addColorStop(1,'#041322ee');b.fillStyle=edge;b.fillRect(0,h*.76,w,h*.24)
  if(id==='badge'){
    const by=mob?y-r*.5:h*.43, radius=r*1.16
    glow(b,x,by,2*radius,'#f4bd52aa');dot(b,x,by,radius,'#102d43')
    b.strokeStyle='#ffd795';b.lineWidth=1.5
    for(let k=0;k<3;k++){
     b.beginPath()
     for(let n=0;n<=48;n++){
       const v=n*Math.PI/24,scale=k===2?(n%2?.27:.54):k===1?.86:1
       b.lineTo(x+Math.cos(v)*scale*radius,by+Math.sin(v)*scale*radius)
     }
     b.stroke()
    }
    dot(b,x,by,radius*.14,'#ffe5a3')
  }
  if(id==='days'||id==='world'){
    for(let i=0;i<40;i++){
      const u=x+(rand()-.5)*r*3.5,v=y-r*(.4+rand()*1.75)
      b.beginPath();b.moveTo(x,y);b.quadraticCurveTo(u,y-r*2.6,u,v);b.strokeStyle='#9affed42';b.stroke();dot(b,u,v,1+rand()*2,'#acffed')
    }
  }
 }
 function draw(t){
  if(c.offsetWidth===0||document.hidden)return
  g.drawImage(bg,0,0,w,h)
  const mob=w<760, amp=mob?.53:1
  for(let j=0;j<15;j++){
    const a=(j-7)/7
    const point=u=>[w*u,y+r*(.11+amp*(.4+a*.4)*Math.sin((u-.54)*6.1)+a*.12)-r*amp*(u**6)*(2.8+a*.48)+r*amp*(1-u)**5*1.25]
    g.beginPath()
    for(let k=0;k<=130;k++)g.lineTo(...point(k/130))
    g.lineWidth=j%5===0?1.6:.65
    const line=grad(g,0,0,w,0)
    line.addColorStop(0,'#7feae000');line.addColorStop(mob?.15:.43,'#73efe433');line.addColorStop(.68,j%3?'#77fcea88':'#ffe3aadc');line.addColorStop(1,'#74efd997')
    g.strokeStyle=line;g.stroke()
    if(j%2===0){
      const u=(t*.000045+j*.173)%1, [px,py]=point(u)
      if(u>.45||mob){glow(g,px,py,15,'#76ffeed9');dot(g,px,py,2.3,'#fff9c5')}
    }
  }
 }
 function resize(){
  w=c.clientWidth;h=c.clientHeight;if(!w||!h)return
  const scale=Math.min(window.devicePixelRatio||1,1.6)
  for(const layer of [c,bg]){layer.width=w*scale;layer.height=h*scale;layer.getContext('2d').scale(scale,scale)}
  paint();draw(0)
 }
 let last=0
 function animate(t){if(t-last>40){draw(t);last=t}if(!reduced.matches&&c.offsetWidth)frame=requestAnimationFrame(animate)}
 window.annualScene=key=>{id=key;cancelAnimationFrame(frame);resize();if(!reduced.matches)frame=requestAnimationFrame(animate)}
 window.addEventListener('resize',resize);reduced.addEventListener('change',()=>window.annualScene(id))
})()
