import * as THREE from 'three';
import {createHarness} from './vendor/papercraft/harness.js';
import {group,createKit,ramp,between} from './paper.js';
import {setting} from './places.js';
import {schoolchild,object,item} from './objects.js';

const response=await fetch('./lesson.json');
if(!response.ok) throw new Error('Missing stage lesson');
const {scene:spec,duration,starts={}}=await response.json();
const H=createHarness({
  ground:'#eee2c8',stock:'#fffaf0',autoOpen:false,
  view:{pitch:34,dist:28,target:[0,1,0]},bounds:{x0:-28,x1:28,z0:-32,z1:32},
  light:{key:'#fff0dd',keyIntensity:2.25,fill:'#d8e7ee',fillIntensity:.82,sky:'#fff6e2',
    ground:'#c3b699',skyIntensity:.53,mapSize:1024,shadowExtent:13,keyDir:[-.68,1.42,.95],
    softness:.15,maxPenumbra:.30,leak:'#987352'},
  lens:{exposure:.93,contrast:1.04,tint:[1,1,1],saturation:1.08,greenDesat:0,
    vignette:.02,focusBand:.8,ramp:.55,maxBlur:2,hazeAmount:0,edgeLine:.07},
});
H.printGround(({g,W,H:h,rnd})=>{
  g.lineWidth=.85;g.strokeStyle='rgba(130,104,70,.065)';
  for(let j=0;j<21;j++){g.beginPath();for(let i=0;i<=75;i++){const x=i/75*W,y=(j+Math.sin(i*.078+j*.44)*.18)*h/20;i?g.lineTo(x,y):g.moveTo(x,y);}g.stroke();}
  for(let i=0;i<1100;i++){g.fillStyle=rnd()>.5?'rgba(140,123,82,.12)':'rgba(255,254,226,.63)';g.fillRect(rnd()*W,rnd()*h,1+rnd()*2,1);}
},{ppu:12});
const kit=createKit(H),stage=group(H.scene);
const scenery=setting(kit,stage,spec.setting);
const foreground=group(stage,0,.22,0);
const prop=object(kit,foreground,spec.prop);
prop.root.position.set(spec.prop==='river'?1.85:3.04,0,.24);
const speaker=schoolchild(kit,foreground,true),listener=schoolchild(kit,foreground);
const count=spec.itemCount;
const origins=Array.from({length:count},(_,i)=>[-.30+(i-(count-1)/2)*.82,.035,1.90]);
const objects=origins.map((origin,i)=>{
  const n=item(kit,foreground,spec.item,i);
  n.position.set(...origin);
  return n;
});
const timing={model:4,response:8,guide:11.2,prompt:21,recall:24,check:32,...starts};
const collecting=spec.action==='collect'||(spec.action==='sort'&&spec.prop==='bin');
const within=(u,a,b)=>Math.max(0,Math.min(1,(u-a)/(b-a)));
const blend=(a,b,v)=>a+(b-a)*v;
const grip=new THREE.Vector3();

function pose(sec,progress) {
  // The scene resets to the moment just before the request. The listener keeps
  // their bag on and the paper returns to the floor throughout independent recall.
  const replay=sec>=timing.prompt;
  const speaking=(!replay && sec>=timing.model && sec<timing.response) || sec>=timing.check;
  const gesture=speaking?.18+.13*Math.sin((sec-(replay?timing.check:timing.model))*4):0;
  speaker.root.scale.setScalar(1.19);
  speaker.root.position.set(-3.03,.03,1.51);
  speaker.arm.rotation.z=-.39+gesture;
  speaker.body.rotation.z=-.025-.018*gesture;
  const settingUp=!replay && sec<timing.model;
  const departure=settingUp?ramp(sec,.62,Math.max(1.30,timing.model-.28)):1;
  let x=.29, lean=0,walk=0;
  if(collecting) {
    const idx=Math.min(count-1,Math.floor(progress*count));
    const t=progress>=1?1:progress*count-idx;
    const origin=origins[idx];
    const previous=idx===0?.29:prop.root.position.x-1.57;
    x=blend(previous,origin[0]-.93,ramp(t,0,.23));
    x=blend(x,prop.root.position.x-1.57,ramp(t,.48,.80));
    lean=between(t,.09,.29,.36,.55)*.86;
    walk=between(t,0,.06,.18,.24)+between(t,.47,.54,.73,.82);
    listener.arm.rotation.z=-.52-lean*.84+between(t,.54,.74,.83,.98)*.84;
  } else {
    x+=.62*ramp(progress,.04,.80);
    listener.arm.rotation.z=-.53+between(progress,0,.29,.79,1)*.67;
    walk=between(progress,0,.11,.35,.58);
  }
  if(settingUp){
    x-=.62*(1-departure);
    walk+=Math.sin(Math.PI*departure)*.68;
  }
  listener.root.position.set(x,.04,1.5);
  listener.root.scale.setScalar(1.20);
  listener.body.position.y=-.29*lean+Math.abs(Math.sin(sec*9))*.06*walk;
  listener.body.rotation.z=-.65*lean+.04*Math.sin(sec*8)*walk;
  listener.legs.forEach((leg,i)=>{leg.rotation.z=.23*Math.sin(sec*8+i*Math.PI)*walk+.12*lean;});
  listener.arm.updateWorldMatrix(true,false);
  grip.set(.76,-.055,.10); listener.arm.localToWorld(grip); foreground.worldToLocal(grip);
}

function act(node,i,progress) {
  const origin=origins[i], t=within(progress,i/count,(i+1)/count);
  node.visible=true;
  node.position.set(...origin);node.scale.setScalar(1.17);node.rotation.set(0,0,-.11+i*.13);
  if(collecting) {
    const sink=['bin','box'].includes(spec.prop);
    node.visible=t<.984||(!sink);
    const lift=ramp(t,.25,.37), release=ramp(t,.76,.96);
    const landX=prop.root.position.x+prop.target[0],landY=sink?prop.target[1]-1.09:.14;
    node.position.set(blend(blend(origin[0],grip.x,lift),landX,release),
      blend(blend(origin[1],grip.y-.16,lift),landY,release)+Math.sin(Math.PI*release)*1.04,
      blend(blend(origin[2],grip.z,lift),prop.root.position.z+prop.target[2],release));
    node.rotation.z+=Math.sin(Math.PI*release)*.48;
  } else if(spec.action==='move') {
    node.position.x+=1.60*ramp(t,.16,.92);node.position.y+=Math.sin(t*Math.PI)*.49;
    node.rotation.z-=t*(spec.item==='ball'?4.6:.22);
  } else if(spec.action==='join') {
    node.position.x=blend(origin[0],1.12+i*.30,ramp(t,.12,.87));node.position.y+=Math.sin(Math.PI*t)*.65;
  } else if(spec.action==='unfold') {
    node.rotation.x=-1.32*(1-ramp(t,.05,.9));node.position.y+=.27*ramp(t,.09,.92);
  } else if(spec.action==='sort') {
    node.position.x=blend(origin[0],(i%2===0?.22:2.10),ramp(t,.08,.92));node.position.y+=Math.sin(t*Math.PI)*.87;
  } else {
    node.position.y+=between(t,.12,.31,.60,.86)*.33;
  }
}
function animate(sec){
  const open=ramp(sec,0,1.02);
  const p=sec<timing.prompt?within(sec,timing.response,timing.guide):0;
  stage.rotation.x=-.08*(1-open);stage.rotation.y=-.025;
  scenery.forEach((n,i)=>{n.rotation.x=-.99*(1-ramp(sec,.045*i,.83+.045*i));});
  prop.model.rotation.x=-1.22*(1-ramp(sec,.12,.93));
  if(prop.lid) prop.lid.rotation.x=-.96*between(p,.41,.62,.91,1);
  pose(sec,p);
  objects.forEach((n,i)=>act(n,i,p));
}
H.onStep(animate);H.onRestart(()=>animate(0));animate(0);
H.setCameraController((sec,dt,{camera,target,setFocus})=>{
  camera.fov=46.2;camera.updateProjectionMatrix();
  target.set(0,1.12,-.15);camera.position.set(1.85,8.62,21.8);
  camera.lookAt(target);setFocus(.1,1.5,.55);
});
H.start();
