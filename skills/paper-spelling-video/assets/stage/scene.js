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
const posting=spec.prop==='sign'&&spec.item==='card'&&spec.action==='move';
const prop=object(kit,foreground,posting?'displayBoard':spec.prop);
prop.root.position.set(posting?1.93:spec.prop==='river'?1.70:2.68,0,spec.prop==='river'?.50:.26);
const pupil=schoolchild(kit,foreground);
const count=spec.itemCount;
const origins=Array.from({length:count},(_,i)=>[-.47+(i-(count-1)/2)*1.56,.04,1.86]);
const items=origins.map((origin,i)=>{
  const node=item(kit,foreground,spec.item,i);node.position.set(...origin);node.scale.setScalar(1.10);return node;
});
const frames=[['intro',0],['discover',6],['story1',12],['story2',17],['memory',21],['prompt',29],['check',43]];
// Evaluate on a nominal 53-second storyboard, stretching each interval to the actual spoken cues.
let previous=-Infinity;
const knots=frames.map(([key,phase])=>{
  const t=Number.isFinite(starts[key])?starts[key]:phase*duration/53;
  if(t<previous||t>duration)throw new Error('Timing must be monotonic and within the film');
  previous=t;return [t,phase];
});
knots.push([duration,53]);
function phaseAt(sec) {
  for(let i=1;i<knots.length;i++){
    if(sec<=knots[i][0]){const [lo,p]=knots[i-1],[hi,q]=knots[i];return p+(q-p)*Math.max(0,Math.min(1,(sec-lo)/Math.max(.001,hi-lo)));}
  }
  return 53;
}
const collecting=spec.action==='collect'||(spec.action==='sort'&&spec.prop==='bin');
const sink=['bin','box'].includes(spec.prop);
const mouth=[prop.root.position.x+prop.target[0],prop.target[1],prop.root.position.z+prop.target[2]];
const near=(a,b,k)=>a+(b-a)*k;
// The first object lands within story1. The remaining objects share story2.
const picks=[[12.08,16.54]];
for(let i=1;i<count;i++){
  const span=3.73/(count-1);
  picks.push([17.04+(i-1)*span,17.04+i*span-.08]);
}
function localPick(t,start,end){return Math.max(0,Math.min(1,(t-start)/(end-start)));}
const grip=new THREE.Vector3();
const postedX=i=>prop.root.position.x+(i-(count-1)/2)*1.18;
function studentPose(t){
  let x=-3.52,z=1.55,bend=0,point=between(t,5.3,6.7,8.1,9.20)*.42,stepAmount=0;
  if(posting){
    for(let i=0;i<count;i++){
      const u=localPick(t,...picks[i]);
      x=near(x,origins[i][0]-1.22,ramp(u,0,.23));
      x=near(x,postedX(i)-.93,ramp(u,.36,.83));z=near(z,1.55,ramp(u,0,.26));z=near(z,.41,ramp(u,.39,.83));
      bend+=between(u,.12,.24,.32,.48)*.8;
      point+=between(u,.58,.78,.90,1)*.88;
      stepAmount+=between(u,0,.04,.19,.23)+between(u,.37,.43,.76,.83);
    }
    const stepBack=ramp(t,picks[count-1][1],22.15);
    x=near(x,-.70,stepBack);z=near(z,1.48,stepBack);
  }else if(collecting){
    for(let i=0;i<count;i++){
      const u=localPick(t,...picks[i]), targetX=origins[i][0]-1.32;
      x=near(x,targetX,ramp(u,0,.24));
      stepAmount+=between(u,0,.05,.22,.27);
      bend+=between(u,.17,.29,.35,.55);
      point+=between(u,.46,.56,.65,.76)*.69;
    }
  }else{
    const approach=ramp(t,12,16.15);
    x+=1.65*approach+.23*ramp(t,20.5,23.1);
    stepAmount=between(t,11.8,12.7,15.45,16.3);
    point+=between(t,16.7,17.8,19.5,20.6)*.77+between(t,22.6,23.3,24.1,25.4)*.51;
  }
  pupil.root.position.set(x,.02,z); pupil.root.scale.setScalar(1.08);
  pupil.body.position.y=-.32*bend+.034*Math.abs(Math.sin(t*6))*stepAmount;
  pupil.body.rotation.z=-.64*bend+.025*Math.sin(t*6)*stepAmount;
  pupil.arm.rotation.z=-.38-.70*bend+point;
  pupil.legs.forEach((leg,i)=>{leg.rotation.z=.22*Math.sin(t*6+i*Math.PI)*stepAmount+.15*bend;});
  pupil.arm.updateWorldMatrix(true,false);grip.set(.75,-.04,.095);
  pupil.arm.localToWorld(grip);foreground.worldToLocal(grip);
}
function pickUp(t,node,i){
  const phase=localPick(t,...picks[i]), origin=origins[i];
  node.visible=phase<.995 || !sink;
  if(phase<.60){
    const lift=ramp(phase,.278,.347);
    node.position.set(near(origin[0],grip.x,lift),near(origin[1],grip.y-.16,lift),near(origin[2],grip.z+.03,lift));
    node.rotation.z=near(-.13+i*.16,.15,lift);
  } else {
    const u=ramp(phase,.60,.90), down=ramp(phase,.87,1);
    const takeX=origin[0]-.20, takeY=1.86, takeZ=1.79;
    const landX=mouth[0]+(sink?0:(i-1)*.43),landY=sink?mouth[1]+.10:.13;
    node.position.set(near(takeX,landX,u),near(takeY,landY,u)+Math.sin(Math.PI*u)*1.15-down*(sink?1.25:0),near(takeZ,mouth[2],u));
    node.rotation.z=.15+Math.sin(u*Math.PI)*.74;
  }
}
function stageGesture(t,node,i) {
  const o=origins[i], begin=12+i*1.45, u=ramp(t,begin,19+i*1.35);
  node.visible=true;node.position.set(...o);node.scale.setScalar(1.1);node.rotation.set(0,0,-.11+i*.15);
  switch(spec.action) {
    case 'unfold': {
      node.position.set(-.82+i*.95,.15+.52*u,1.68);
      node.rotation.x=-1.40*(1-u)+.04*Math.sin(t+i)*u;
      node.rotation.z+=(i-1)*.28*u;break;
    }
    case 'join':
      node.position.set(near(o[0],.66+(i-1)*.49,u),o[1]+.65*u+Math.sin(Math.PI*u)*.38,near(o[2],1.54,u));
      node.rotation.z=near((i-1)*.34,0,u);break;
    case 'sort': {
      const dest=i%2===0?-.25:2.32;
      node.position.set(near(o[0],dest+(i===2?.45:0),u),o[1]+Math.sin(Math.PI*u)*1.16,near(o[2],1.15,u));
      break;
    }
    case 'move':
      node.position.set(near(o[0],o[0]+1.77,u),o[1]+Math.abs(Math.sin(u*2*Math.PI))*.44,near(o[2],.88,u));
      node.rotation.z-=u*(spec.item==='ball'?4.6:.22);break;
    case 'point':
      node.position.y+=.20*between(t,16+i*.79,16.52+i*.79,17.12+i*.79,17.70+i*.79);
      break;
  }
}
function postCard(t,node,i){
  const p=localPick(t,...picks[i]),lift=ramp(p,.20,.32),stick=ramp(p,.78,.91);
  const o=origins[i];
  // The panel is centred at z=.09 and has .05 thickness. Each card is .055
  // thick when scaled, so its back touches the front face with a .002 gap.
  const flushZ=prop.root.position.z+.09+.025+.0275+.002;
  node.position.set(near(near(o[0],grip.x,lift),postedX(i),stick),
    near(near(o[1],grip.y-.34,lift),1.78,stick),near(near(o[2],grip.z+.02,lift),flushZ,stick));
  node.rotation.z=near((1-lift)*(-.13+i*.14),0,stick);
}
function animate(sec){
  const t=phaseAt(sec),open=ramp(t,0,2.3);
  stage.rotation.x=-.10*(1-open);stage.rotation.z=.032*(1-open);stage.rotation.y=-.04;
  scenery.forEach((p,i)=>{p.rotation.x=-1.35*(1-ramp(t,.16+i*.11,1.64+i*.11));});
  prop.model.rotation.x=-1.38*(1-ramp(t,.67,2.10));
  if(prop.lid){const finish=picks[picks.length-1][1];prop.lid.rotation.x=-1.19*between(t,13.2,14.2,finish,finish+.72);}
  studentPose(t);
  items.forEach((node,i)=>{if(posting)postCard(t,node,i);else if(collecting)pickUp(t,node,i);else stageGesture(t,node,i);});
}
H.onStep(animate);H.onRestart(()=>animate(0));animate(0);
H.setCameraController((sec,dt,{camera,target,setFocus})=>{
  const t=phaseAt(sec),lift=ramp(t,0,5),inStory=between(t,12,16,24,28);
  camera.fov=47.4-1.02*lift-.65*inStory;camera.updateProjectionMatrix();
  target.set(0,1.10,-.32);camera.position.set(2.29-.50*lift+.16*Math.sin(t*.11),9.68-.36*inStory,23.0-.42*lift);
  camera.lookAt(target);setFocus(.1,1.5,.55);
});
H.start();
