/* Draws the canvas projection used by the shared explanation chat. */
const circle = Math.PI * 2;

export function mountHologram(canvas, paint = paintProjection) {
  const ctx = canvas.getContext("2d");
  const motion = matchMedia("(prefers-reduced-motion: reduce)");
  let phase = "ready", visible = false, frame = 0, last = 0, time = 0, beat = 0, disposed = false;
  function draw(now) {
    frame = 0;
    if (disposed || !visible || document.hidden || !ctx) return;
    const width = canvas.clientWidth, height = canvas.clientHeight;
    if (!width || !height) return;
    const cadence = phase === "ready" ? 55 : 32;
    if (motion.matches || !last || now-last >= cadence) {
      const scale = Math.min(devicePixelRatio || 1, 1.5);
      if (canvas.width !== Math.round(width*scale) || canvas.height !== Math.round(height*scale)) {
        canvas.width = Math.round(width*scale); canvas.height = Math.round(height*scale);
      }
      if (!motion.matches) time += Math.min((now-last)/1000,.1) * (phase==="ready" ? .52 : phase==="speaking" ? 1.27 : .88);
      last = now;
      ctx.setTransform(scale,0,0,scale,0,0);
      ctx.clearRect(0,0,width,height);
      ctx.save();
      paint(ctx,width,height,time,phase,motion.matches ? 0 : beat);
      ctx.restore();
      beat *= .86;
    }
    if (!motion.matches) frame = requestAnimationFrame(draw);
  }
  function redraw() {
    if (disposed) return;
    cancelAnimationFrame(frame);
    last = 0;
    frame = requestAnimationFrame(draw);
  }
  const size = new ResizeObserver(redraw);
  size.observe(canvas);
  const seen = new IntersectionObserver(([entry]) => {visible=entry.isIntersecting;redraw();});
  seen.observe(canvas);
  motion.addEventListener("change",redraw);
  document.addEventListener("visibilitychange",redraw);
  return {
    phase(value) {if (phase!==value) {phase=value;redraw();}},
    pulse() {beat=1;},
    destroy() {
      disposed=true;cancelAnimationFrame(frame);size.disconnect();seen.disconnect();
      motion.removeEventListener("change",redraw);document.removeEventListener("visibilitychange",redraw);
    }
  };
}

function line(c,points,stroke,width=1) {
  c.beginPath();
  points.forEach(([x,y],index)=>index ? c.lineTo(x,y) : c.moveTo(x,y));
  c.strokeStyle=stroke;c.lineWidth=width;c.stroke();
}
function ellipse(c,x,y,rx,ry,angle,start,end,stroke,width=1) {
  c.beginPath();c.ellipse(x,y,rx,ry,angle,start,end);
  c.strokeStyle=stroke;c.lineWidth=width;c.stroke();
}
function light(c,x,y,radius,color) {
  const glow=c.createRadialGradient(x,y,0,x,y,radius);
  glow.addColorStop(0,color);glow.addColorStop(1,"#07131b00");
  c.fillStyle=glow;c.fillRect(x-radius,y-radius,radius*2,radius*2);
}
const belt = Array.from({length:6},(_,i)=>[Math.cos(i*circle/6),Math.sin(i*circle/6)]);
function crystal(c,x,y,r,angle,energy) {
  const points=[[0,-1.2,0],[0,1.16,0],...belt.map(([u,v])=>[u*.73,-.12,v*.73]),...belt.map(([u,v])=>[u*.55,.3,v*.55])];
  const projected=points.map(([px,py,pz])=>{
    const a=px*Math.cos(angle)-pz*Math.sin(angle), z=px*Math.sin(angle)+pz*Math.cos(angle);
    return [x+r*(a+py*.13),y+r*(py*.97+z*.21),z];
  });
  const faces=[];
  for(let i=0;i<6;i++){
    const j=(i+1)%6;
    for(const indices of [[0,2+i,2+j],[2+i,8+i,8+j,2+j],[1,8+j,8+i]]){
      const path=indices.map(k=>projected[k]);
      faces.push({path,depth:path.reduce((n,p)=>n+p[2],0)/path.length});
    }
  }
  faces.sort((a,b)=>a.depth-b.depth);
  for(const {path,depth} of faces){
    c.beginPath();path.forEach(([a,b],j)=>j?c.lineTo(a,b):c.moveTo(a,b));c.closePath();
    const shade=c.createLinearGradient(x-r*.55,y-r,x+r*.55,y+r);
    shade.addColorStop(0,depth>0?"#c8fff1b0":"#477bce43");
    shade.addColorStop(.44,depth>0?"#62d7dc66":"#1849524d");
    shade.addColorStop(1,depth>0?"#2b78a39c":"#28549b56");
    c.fillStyle=shade;c.fill();c.strokeStyle=depth>0?"#b4f9f5d6":"#6ca9c45c";c.lineWidth=depth>0?1.3:.7;c.stroke();
  }
  light(c,x,y-r*.12,r*.92,"rgba(144,255,242,"+(.13+energy*.11)+")");
  for(const [a,b,z] of projected){if(z>=0){c.fillStyle="#d6fff5";c.fillRect(a-1.1,b-1.1,2.2,2.2);}}
}

function dial(c,x,y,r,t,energy){
  ellipse(c,x,y,r*1.11,r*1.11,0,0,circle,"#88d6d93a");
  ellipse(c,x,y,r*.89,r*.89,0,0,circle,"#77d3de66");
  for(let i=0;i<96;i++){
    const a=i*circle/96,u=Math.cos(a),v=Math.sin(a),inner=i%8===0?.96:1.012;
    line(c,[[x+r*inner*u,y+r*inner*v],[x+r*1.038*u,y+r*1.038*v]],i%8===0?"#ccfff1":"#7fcdc789",i%8===0?1.5:.8);
  }
  for(let i=0;i<4;i++){
    const a=i*circle/4+t*.12;
    ellipse(c,x,y,r,r,0,a,a+.58,"#9ee2d5",2.1);
    ellipse(c,x,y,r*.82,r*.82,0,-a+.1,-a+.8,"#4ba7c19e",2.2+energy);
  }
}
// Three paired transmission lines link the projection to the glass perimeter.
function projectionTraces(c,w,h,x,y,r,t,energy) {
  const reach = Math.min(w*.20,r*1.22);
  for (let i=0;i<3;i++) {
    const side=i===1?-1:1;
    const originX=x+side*r*(i===0?.7:.95);
    const originY=y+r*(i===0?-.84:i===1?.48:.36);
    const bend=originX+side*reach*.31;
    const rise=r*(i===1?.2:-.23);
    const endX=side>0?w-16:Math.max(18,originX-reach*1.7);
    for(let lane=0;lane<2;lane++){
      const yy=originY+lane*3;
      line(c,[[originX,yy],[bend,yy],[bend+side*Math.abs(rise),yy+rise],[endX,yy+rise]],lane?"#689ea041":"#80d8d36e",.9);
    }
    const offset=(t*(.11+i*.025)+i*.33)%1;
    const startX=bend+side*Math.abs(rise);
    const signalX=startX+(endX-startX)*offset;
    ellipse(c,endX,originY+rise,2.8,2.8,0,0,circle,"#a6dfd4a8",.9);
    light(c,signalX,originY+rise,3.5+energy*3,"#8ef1edbd");
  }
  const mx=Math.max(24,x-r*1.45),my=y-r*.87,rr=Math.max(7,Math.min(17,r*.085));
  ellipse(c,mx,my,rr,rr,0,0,circle,"#99cfd26b");
  ellipse(c,mx,my,rr*.69,rr*.69,0,t*.42,t*.42+3.6,"#9ae1d9bb",1.4);
  for(let i=0;i<8;i++){
    const a=i*circle/8;
    line(c,[[mx+rr*1.06*Math.cos(a),my+rr*1.06*Math.sin(a)],[mx+rr*1.28*Math.cos(a),my+rr*1.28*Math.sin(a)]],"#74b8bd75");
  }
  const base=y+r*1.22;
  line(c,[[x-r*.6,base],[x-r*.53,base+3],[x+r*.56,base+3]],"#73b8b55c");
}

function projectionField(c,w,h,t,phase,beat,subject){
  const narrow=w<480, x=narrow?w*.76:w*.745, y=h*(narrow?.38:.48);
  const r=Math.max(16,Math.min(w*(narrow?.20:.165),h*.327));
  const energy=(phase==="speaking"?.82:phase==="replying"?.58:phase==="thinking"?.42:.13)+beat*.42;
  const drift=t*.34;
  light(c,x,y,r*2.2,"#1e7c875e");light(c,w*.16,h*.84,h*.45,"#2c695c28");
  for(let i=0;i<8;i++){
    const yy=h*(.08+i*.12), offset=Math.sin(.5*i+drift*.2)*7, bend=w*(.13+.06*(i%4));
    line(c,[[0,yy],[bend,yy],[bend+19,yy-10],[x-r*1.21+offset,yy-10]],"#82c7ac23",.8);
    const px=((t*(5+i)+i*w*.135)%(w+35))-14;
    c.fillStyle=i%3?"#7cc5b275":"#9edcc794";c.fillRect(px,yy-(px>bend+18?11:1),5,1.4);
  }
  for(let j=0;j<50;j++){
    const px=((j*139.71+t*(j%4+1)*.9)%w), py=((j*83.52+h*.12+Math.sin(t*.26+j)*3)%h);
    c.fillStyle=j%7?"#7dd4d34d":"#d7fff0a1";c.fillRect(px,py,j%7?1:2,1.5);
  }
  for(const [px,py,sx,sy] of [[13,13,1,1],[w-13,13,-1,1],[13,h-13,1,-1],[w-13,h-13,-1,-1]]){
    line(c,[[px,py+sy*13],[px,py],[px+sx*24,py]],"#9eedd8ab");
  }
  projectionTraces(c,w,h,x,y,r,t,energy);
  subject(c,x,y,r,t,energy);
  const by=h*.79,span=Math.min(w*.37,280),start=x-span*.5;
  for(let i=0;i<48;i++){
    const f=i/47, amp=(2+energy*(4+9*Math.abs(Math.sin(f*9+t*3))))*(.25+.75*Math.sin(Math.PI*f));
    line(c,[[start+span*f,by-amp],[start+span*f,by+amp]],i%6?"#6db4b561":"#c3f4deaa");
  }
}
function orbitalPrism(c,x,y,r,t,e){
  dial(c,x,y,r,t,e);
  ellipse(c,x,y,r*.77,r*.24,-.32,0,circle,"#88d9e7af");
  crystal(c,x,y,r*.58,t*.44,e);
  ellipse(c,x,y,r*.77,r*.24,-.32,.24,2.7,"#c6f7f3d6",1.6);
}
export function paintProjection(c,w,h,t,phase,beat){
  projectionField(c,w,h,t,phase,beat,orbitalPrism);
}
