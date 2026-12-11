import * as THREE from 'three';
import { makeCard } from 'papercraft/lib/paperkit-3d.js';

export const group = (parent,x=0,y=0,z=0) => {
  const node = new THREE.Group(); node.position.set(x,y,z); parent.add(node); return node;
};
export function polygon(g, pts, color) {
  g.fillStyle=color; g.beginPath();
  pts.forEach(([x,y],i)=>i?g.lineTo(x,y):g.moveTo(x,y)); g.closePath(); g.fill();
}
export function stroke(g, pts, color, width = .045) {
  g.strokeStyle=color; g.lineWidth=width; g.lineJoin='round';g.lineCap='round';g.beginPath();
  pts.forEach(([x,y],i)=>i?g.lineTo(x,y):g.moveTo(x,y)); g.stroke();
}
export function dot(g,x,y,rx,ry,col) {
  g.fillStyle=col;g.beginPath();g.ellipse(x,y,rx,ry,0,0,Math.PI*2);g.fill();
}
export const box = (x,y,w,h) => [[x,y],[x+w,y],[x+w,y+h],[x,y+h]];
export function oval(rx,ry,cy=0,n=24,cx=0) {
  return Array.from({length:n},(_,i)=>{let a=i/n*2*Math.PI;return[cx+rx*Math.cos(a),cy+ry*Math.sin(a)];});
}
export function star(n,outer,inner,cy=0) {
  return Array.from({length:n*2},(_,i)=>{let a=i*Math.PI/n+Math.PI/2,r=i%2?inner:outer;return[Math.cos(a)*r,cy+Math.sin(a)*r];});
}
export function createKit(H) {
  let index=5;
  function cut(parent, pts, color, draw=null, x=0,y=0,z=0, options={}) {
    const mesh=makeCard(pts,{paper:H.paper,paint(p){p.fill(color);if(draw)p.draw(()=>draw(p.g));},
      edgeWidth:.028,thickness:.05,back:'mirror',tone:.015,effects:0,pxPerUnit:53,seed:index++,
      contact:{amount:.035,height:.12},...options});
    mesh.position.set(x,y,z);parent.add(mesh);return mesh;
  }
  function horizontal(parent,pts,col,draw,x=0,y=0,z=0){
    const mesh=cut(parent,pts,col,draw,x,y,z);mesh.rotation.x=-Math.PI/2;return mesh;
  }
  return {cut,horizontal};
}
export const ramp=(t,a,b)=>{const k=Math.max(0,Math.min(1,(t-a)/Math.max(.01,b-a)));return k*k*(3-2*k);};
export function between(t,a,b,c,d){return ramp(t,a,b)*(1-ramp(t,c,d));}
