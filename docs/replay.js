const $ = id => document.getElementById(id);
const cases = [...new Set(RUNS.map(r=>r.case))];
const stories = [
 ['A 20-minute transfer looks like 80','At 02:00 the clock jumps to 03:00. Search offers A, but the ticket desk rejects it. The second model call recovers the trip.'],
 ['A successful hold loses 55 minutes','The clock runs through 01:00 twice. Train A looks 20 minutes in the past. The agent never sees it and takes B. Every tool call succeeds.'],
 ['Even a 30-minute jump breaks search','On Lord Howe Island the clock advances by half an hour. Train A appears to give 50 minutes. In real time the passenger only has 20.'],
 ['A night without a clock change','The same spacing as the spring trip, one week later. Both searches should remove A and offer B first.'],
 ['Thirty minutes counts, 29 does not','The train crosses midnight in Kolkata. No offset change occurs. This checks that the fix preserves a transfer exactly at the cutoff.']
];
let index=1, timer;
$('watch').onclick=()=>{$('cinema').showModal();$('movie').play().catch(()=>{})};
$('close').onclick=()=>$('cinema').close();
$('cinema').onclose=()=>$('movie').pause();
const fmt = n=>n.toLocaleString('en-US');
const duration = n=>n<1?'<1 ms':Math.round(n)+' ms';
const stamp = s=>s.slice(11,16)+' UTC'+s.slice(19);
const rejects = r=>r.events.filter(e=>e.name==='hold_train'&&!e.result.accepted).length;
const text = (node,value)=>node.textContent=value;
function button(label,fn){
 const b=document.createElement('button');text(b,label);b.onclick=fn;return b;
}
cases.forEach((name,i)=>$('cases').append(button(name,()=>{index=i;render()})));
$('rep').add(new Option('Sentry sample',0));
for(const rep of new Set(RUNS.map(r=>r.repeat))) $('rep').add(new Option('Local run '+rep,rep));
$('rep').onchange=()=>render();
function row(table,values){
 const tr=$(table).insertRow();
 values.forEach(v=>text(tr.insertCell(),v));
 return tr;
}
function eventButton(event,max){
 const b=document.createElement('button'), extra=document.createElement('pre');
 b.className='event';b.setAttribute('aria-expanded','false');
 const label=event.name==='chat'?'Llama → '+event.result:event.name==='find_connections'?'Search → '+event.result.map(x=>x.id).join(', '):'Hold '+event.args.train+' → '+(event.result.accepted?'accepted':'rejected');
 const tint=document.createElement('i');tint.style.width=100*event.ms/max+'%';
 const name=document.createElement('span'),time=document.createElement('span');
 text(name,label);text(time,(event.input?event.input+event.output+' tok · ':'')+duration(event.ms));
 b.append(tint,name,time);
 extra.hidden=true;text(extra,JSON.stringify(event,null,2));
 b.onclick=()=>{extra.hidden=!extra.hidden;b.setAttribute('aria-expanded',String(!extra.hidden))};
 return [b,extra];
}
function render(play=false){
 clearInterval(timer);text($('play'),'▶ Replay calls');$('play').disabled=false;
 [...$('cases').children].forEach((b,i)=>b.setAttribute('aria-pressed',String(i===index)));
 const rep=Number($('rep').value), data=rep?RUNS:SENTRY_RUNS;
 const pair=data.filter(r=>r.case===cases[index]&&(!rep||r.repeat===rep)).sort((a,b)=>Number(a.variant==='instant')-Number(b.variant==='instant'));
 const first=pair[0], max=Math.max(...pair.flatMap(r=>r.events.map(e=>e.ms)));
 text($('headline'),stories[index][0]);text($('explain'),stories[index][1]);
 text($('place'),first.zone.replaceAll('_',' '));
 text($('arrival'),'Arrival · '+first.arrival.slice(0,10)+' · '+stamp(first.arrival));
 $('trains').replaceChildren();
 first.rows.forEach(t=>{
   const tr=row('trains',[t.id,stamp(t.depart),t.minutes+' min',t.elapsed+' min']);
   if((t.minutes>=30)!==(t.elapsed>=30))tr.cells[2].className='bad';
   if(t.id===first.expected)tr.cells[3].className='good';
 });
 $('panels').replaceChildren();
 const steps=[];
 pair.forEach((r,i)=>{
   const card=document.createElement('article');
   const badge=r.delay?'+'+r.delay+' min':rejects(r)?'Retry':'Earliest';
   card.innerHTML='<div class="spread"><h3></h3><span class="tag"></span></div><div class="stats"></div>';
   text(card.querySelector('h3'),i?'After · UTC':'Before · local time');
   text(card.querySelector('.tag'),badge);
   for(const [key,value] of [['Train',r.held],['Tokens',r.tokens],['Duration',(r.ms/1000).toFixed(2)+' s']]){
     const box=document.createElement('div');box.innerHTML='<small>'+key+'</small><b></b>';text(box.lastChild,value);card.querySelector('.stats').append(box);
   }
   r.events.forEach((e,j)=>{
     const [b,p]=eventButton(e,max);card.append(b,p);
     if(play){b.style.visibility='hidden';(steps[j]??=[]).push(b)}
   });
   const d=document.createElement('details');d.innerHTML='<summary>Trace & conversation IDs</summary><pre></pre>';
   text(d.lastChild,r.trace+'\n'+r.conversation);card.append(d);
   if(!rep&&index<2){
     const pic=document.createElement('a');pic.className='evidence';pic.target='_blank';pic.rel='noopener';
     pic.href='proof/'+(index?'fall':'spring')+(i?'-after':'-before')+'.jpg';
     text(pic,'Inspect Sentry screenshot ↗');
     const thumb=document.createElement('img');thumb.src=pic.href;thumb.alt=cases[index]+' '+r.variant+' trace in Agent Activity';
     pic.append(thumb);card.append(pic);
     if(!index&&!i){const retry=document.createElement('a');retry.className='evidence';retry.href='proof/retry.jpg';retry.target='_blank';retry.rel='noopener';text(retry,'Inspect the 260-token retry ↗');card.append(retry)}
   }
   $('panels').append(card);
 });
 if(play){
   $('play').disabled=true;text($('play'),'Replaying…');
   timer=setInterval(()=>{
     steps.shift().forEach(b=>b.style.visibility='visible');
     if(!steps.length){clearInterval(timer);$('play').disabled=false;text($('play'),'▶ Replay calls')}
   },550);
 }
}
$('play').onclick=()=>render(true);
text($('totals'),'50 local runs · 10 Sentry runs');
for(const data of [RUNS,SENTRY_RUNS]){
for(const variant of ['wall','instant']){
 const group=data.filter(r=>r.variant===variant).sort((a,b)=>a.ms-b.ms);
 const mid=(group[Math.floor(group.length/2)].ms+group[Math.floor((group.length-1)/2)].ms)/2;
 row('summary',[(data===RUNS?'Local · ':'Sentry · ')+(variant==='wall'?'Before':'After'),group.filter(r=>r.delay===0).length+' / '+group.length,group.reduce((n,r)=>n+rejects(r),0),fmt(group.reduce((n,r)=>n+r.tokens,0)),duration(mid)]);
}
}
render();
