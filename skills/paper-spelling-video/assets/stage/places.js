import {group,polygon,stroke,dot,box,oval} from './paper.js';

function gardenTree(kit,root,x,z,size,warm=false){
  const a=group(root,x,0,z);a.scale.setScalar(size);
  const col=warm?'#d39d53':'#619777', side=warm?'#b17f42':'#467b69';
  const pts=[[-.18,0],[.18,0],[.20,.92],[.69,.98],[.99,1.27],[1.06,1.67],[.92,2.04],[.74,2.14],[.70,2.40],[.43,2.70],[.16,2.78],[-.07,2.71],[-.34,2.75],[-.62,2.56],[-.74,2.34],[-.99,2.12],[-1.07,1.76],[-.95,1.45],[-.65,1.19],[-.18,1.06]];
  kit.cut(a,pts,col,g=>{
    polygon(g,[[-.18,0],[.18,0],[.18,.96],[.64,1.45],[.43,1.37],[.12,1.13],[.04,2.17],[-.09,1.30],[-.50,1.73],[-.44,1.52],[-.13,1.04]],'#6e775a');
    for(let j=0;j<12;j++){const px=Math.sin(j*3.27)*.65,py=1.63+(j%4)*.19;stroke(g,[[px-.11,py+.05],[px,py],[px+.06,py+.06]],side,.05);}
  }); const flank=kit.cut(a,[[-.12,.08],[.12,.08],[.16,1.05],[.50,1.42],[.63,1.96],[.37,2.40],[0,2.64],[-.40,2.30],[-.60,1.85],[-.46,1.39],[-.16,1.05]],side);
  flank.rotation.y=1.57; return a;
}
function bench(k,p,x,z,s=1){
  const a=group(p,x,0,z);a.scale.setScalar(s);
  k.cut(a,[[-1.45,.03],[-1.18,.03],[-1.15,.49],[.90,.49],[.99,.03],[1.24,.03],[1.13,.53],[1.39,.58],[1.35,.72],[1.2,.73],[1.16,1.24],[-1.22,1.24],[-1.18,.72],[-1.48,.64]],'#a4774f',g=>{
    for(const y of [.76,.98,1.19])stroke(g,[[-1.21,y],[1.20,y]],'#e1ad76',.09);
    for(const x of [-.88,.88]){stroke(g,[[x,.07],[x,.67]],'#455f55',.12);dot(g,x,1.01,.03,.03,'#645542');}
  });return a;
}
function house(k,p,x,z,s,front,roof) {
  const a=group(p,x,0,z);a.scale.setScalar(s);
  k.cut(a,[[-1.1,0],[1.14,0],[1.14,1.64],[1.34,1.68],[.10,2.66],[-1.33,1.71],[-1.1,1.58]],front,g=>{
    polygon(g,[[-1.40,1.64],[.10,2.68],[1.43,1.62],[1.17,1.56],[.10,2.36],[-1.03,1.55]],roof);
    polygon(g,box(-.23,0,.53,1.04),'#476e72');
    for(let i=0;i<2;i++){let x=i? .54:-.84;polygon(g,box(x,.79,.33,.44),'#f0be79');stroke(g,[[x+.165,.78],[x+.165,1.23]],'#6c8076',.04);}
    dot(g,.18,.5,.04,.04,'#e4c187');for(let i=0;i<8;i++){let px=-.92+(i%4)*.60;stroke(g,[[px,.28+(i%3)*.32],[px+.10,.28+(i%3)*.32]],'#b99d82',.025);}
  });return a;
}
function peak(k,p,x,z,w,h,base,side) {
  const a=group(p,x,0,z);
  k.cut(a,[[-w/2,0],[-w*.33,h*.28],[-w*.21,h*.42],[.06*w,h],[.19*w,h*.71],[.27*w,h*.52],[w*.51,0]],base,g=>{
    polygon(g,[[w*.06,h],[w*.105,h*.46],[w*.29,h*.2],[w*.51,0],[-.05*w,0],[-.02*w,.4*h]],side);
    polygon(g,[[-w*.15,.54*h],[.06*w,h],[.19*w,.71*h],[.10*w,.76*h],[.07*w,.68*h],[.03*w,.83*h],[-.04*w,.73*h],[-.03*w,.82*h]],'#f7ebcc');
  });return a;
}
function windowCard(k,p,x,z) {
  const a=group(p,x,0,z);
  k.cut(a,box(-1.55,.96,3.10,2.47),'#b98c65',g=>{
    polygon(g,box(-1.36,1.18,2.72,2.02),'#9ecbd0');
    polygon(g,[[-1.36,1.18],[-1.36,1.75],[-.68,2.03],[0,1.71],[.63,2.05],[1.36,1.91],[1.36,1.18]],'#8fa884');
    stroke(g,[[0,1.16],[0,3.21]],'#e9d6a9',.095);stroke(g,[[-1.34,2.13],[1.34,2.13]],'#e9d6a9',.085);
    polygon(g,box(-1.54,1,3.08,.16),'#f2e4bd');
  });return a;
}
export function setting(k,root,style) {
  const pieces=[];
  const base=group(root);const board=[[-7.7,-4.1],[-7.20,-4.55],[6.7,-4.43],[7.54,-3.87],[7.53,3.78],[7.14,4.17],[-6.93,4.34],[-7.65,3.77]];
  k.horizontal(base,board,'#426e69',null,0,.10,0);
  const indoor=['home','classroom'].includes(style);
  k.horizontal(base,board.map(([x,y])=>[x*.985,y*.977]),indoor?'#e5c69a':'#e1d8ac',g=>{
    if(indoor){for(let i=-5;i<=5;i++){stroke(g,[[-8,i],[8,i]],'#c3a27c',.033);for(let j=-3;j<3;j++)stroke(g,[[j*3.2+(i%2)*1.2,i],[j*3.2+(i%2)*1.2,i+1]],'#c3a27c',.027);}}
    else{
      for(let i=0;i<5;i++)stroke(g,[[-8,-2.25+i*.13],[-4,-1.4+i*.13],[-.5,-2.08+i*.13],[4,-1.41+i*.13],[8,-.45+i*.13]],i%2?'#cfbb8c':'#efe2ba',.15);
      for(let i=0;i<40;i++){let x=Math.sin(i*32.78)*7,y=Math.cos(i*3.73)*3.7;stroke(g,[[x-.07,y],[x,y+.12],[x+.013,y],[x+.12,y+.1]],'#a5b38b',.025);}
    }
  },0,.17,0);
  const props=group(root,0,.22,0);
  if(style==='park'){
    pieces.push(gardenTree(k,props,-4.45,-1.85,1.61),gardenTree(k,props,-2.85,-2.75,1.02,true),gardenTree(k,props,4.90,-2.35,1.24));
    pieces.push(bench(k,props,.46,-1.82,.96));
  } else if(style==='mountain'||style==='river'){
    pieces.push(peak(k,props,-2.9,-2.4,6.9,3.55,'#9ab09b','#708f89'),peak(k,props,.62,-3.0,6.5,4.37,'#94aaa3','#648a8b'),peak(k,props,3.98,-2.65,4.15,2.9,'#9bb79d','#6e9a88'));
    if(style==='river')k.horizontal(props,[[-7,2.5],[-4,2.32],[-1,1.6],[2,.98],[4,1.5],[7,1.04],[7,.35],[4,.67],[2,.24],[-1,.83],[-4,1.68],[-7,1.50]],'#65afbb');
    else pieces.push(gardenTree(k,props,4.76,-.9,.78));
  } else if(style==='town') {
    pieces.push(house(k,props,-4.7,-2.1,1.22,'#d6b993','#ad6748'),house(k,props,-2.05,-2.55,1.48,'#adbd9e','#66878a'),
      house(k,props,.63,-2.75,.97,'#dfc9a9','#b36e4b'),house(k,props,4.05,-2.35,1.22,'#dfc896','#9b694c'));
  } else {
    const wall=k.cut(props,[[-6.4,0],[6.3,0],[6.2,3.88],[-6.35,3.98]],style==='home'?'#d8bc9d':'#d6ceb2',g=>{
      for(let y=.30;y<.78;y+=.28)stroke(g,[[-6.4,y],[6.4,y]],'#b49c79',.045);
      for(let i=-6;i<=6;i++)stroke(g,[[i,.03],[i,.74]],'#b49c79',.022);
    },0,0,-3.2);pieces.push(wall);
    pieces.push(windowCard(k,props,-3.60,-2.94));
    if(style==='classroom'){
      const board=group(props,1.23,0,-2.94);pieces.push(board);k.cut(board,box(-2.42,.98,4.85,2.1),'#b78a5e',g=>{
        polygon(g,box(-2.28,1.12,4.56,1.80),'#52877b');
        stroke(g,[[-1.4,1.52],[-.88,2.48],[-.37,1.54],[-1.4,1.52]],'#d3dcc4',.035);
        g.strokeStyle='#d3dcc4';g.lineWidth=.035;g.beginPath();g.arc(.62,2.08,.37,0,2*Math.PI);g.stroke();
      });} else {
      pieces.push(bench(k,props,1.75,-1.89,1.27));pieces.push(gardenTree(k,props,4.82,-2.37,.79));
    }
  }
  return pieces;
}

export {gardenTree};
