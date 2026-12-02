'use strict';
const cfg=window.OPPORTUNITY_PORTAL_CONFIG||{};
const $=id=>document.getElementById(id);
const categoryNames={academic:'Academic careers',government:'Government & deputation',international:'International organizations',research:'Funded research',consultancy:'Consultancy projects',awards:'Awards & fellowships'};
const apiBase=(cfg.url||'').replace(/\/$/,'');
let verified=[],pending=[],noticeEvidence={},scanHealth=null,sourceRegistry=[];
function el(tag,value,className){const n=document.createElement(tag);if(value!==undefined)n.textContent=String(value);if(className)n.className=className;return n;}
function dateOf(value){if(!value)return null;const d=new Date(value);return Number.isNaN(d.getTime())?null:d;}
function expired(o){const d=dateOf(o.deadline_at);return !!d&&d.getTime()<Date.now();}
const focusTerms=/\b(information (?:technology|systems|management)|knowledge management|computer science|computing|software|data (?:science|analytics|engineering|management)|business analytics|business intelligence|artificial intelligence|machine learning|generative ai|digital (?:transformation|technology|governance|economy|infrastructure)|cloud computing|high.performance computing|hpc|cybersecurity|cyber security|blockchain|quantum computing|internet of things|iot|automation|management information systems|mis|technology management|decision support|fintech|financial technology|enterprise systems|information security|database|programming|python|analytics|digitalization|digitisation|digitization|e.governance|digital public infrastructure|ict|it systems|ai\/ml|operations research|optimization|optimisation|cse|computer applications|computer engineering|software engineering|information science|information and communication technology|erp|enterprise resource planning|ai|ml|deep learning|natural language processing|computer vision|big data|data mining|decision sciences?|computational modeling|computational modelling|digital forensics|it strategy|technology policy|science and technology policy|digital innovation|information retrieval|human computer interaction|human-computer interaction|distributed systems|computer networks|educational technology|learning analytics|marketing analytics|financial analytics|business information systems|information systems management|digital business|information technology management|information and knowledge management)\b/i;
const unrelatedDisciplines=/\b(agriculture|agronomy|horticulture|veterinary|nursing|dentistry|pharmacology|physiotherapy|anatomy|botany|zoology|geology|civil engineering|mechanical engineering|chemical engineering|literature|linguistics|history|archaeology|fine arts|music|physical education|sports coaching|marketing|economics|econometrics|finance|accounting|accountancy|human resource management|human resources|hrm|organizational behavior|organisational behaviour|organizational behaviour|consumer behavior|consumer behaviour|sales|hospitality|tourism|law|sociology|psychology)\b/i;
const seniorScientific=/\b(deputation|scientist|scientific attache|scientific attaché|senior adviser|senior advisor|adviser|advisor|specialist|mission director|technical director|joint director|deputy director|policy lead|research officer|innovation lead|technology lead)\b/i;
function excludedOpportunity(o){const value=String(o.title||'')+' '+String(o.official_url||'');let decoded=value;try{decoded=decodeURIComponent(value);}catch{}return /(?:archiv|archiev|congratulations|faculty[-_ ](?:profiles?|directory|manual|research publications|forum|orientation)|staff directory|\/profile\/|\/people\/|press[-_ ]release|policy for appointment|syllabus|shortlisted candidates|selected candidates|recruitment results|notification.of.results|declaration.of.results|interview schedule|announcement of seminar|application form|document_template|non[-_ ]faculty|non[-_ ]teaching|\/chatbot|world-bank-group-values|\/facfor\/)/i.test(decoded)||/^(https?:\/\/|\/content\/)/i.test(o.title||'')||noticeEvidence[canonicalNotice(o.official_url)]?.state==='excluded';}
function relevantToFocus(o){
 const title=String(o.title||'');
 const details=[o.description,o.qualifications,o.eligibility].join(' ');
 if(focusTerms.test(title))return true;
 if(unrelatedDisciplines.test(title))return false;
 if(focusTerms.test(details))return true;
 if(['government','consultancy','international'].includes(o.category)&&seniorScientific.test(title))return true;
 return o.category==='academic'&&/\b(faculty|professor|lecturer|teaching)\b/i.test(title);
}
function academicTeachingRole(o){
 if(o.category!=='academic')return true;
 const title=String(o.title||'').toLowerCase();
 const excluded=/\b(non[- ]teaching|non[- ]academic|administrative|administration|registrar|librarian|library assistant|accountant|accounts officer|finance officer|office assistant|office attendant|clerical|clerk|stenographer|driver|security guard|security officer|maintenance|technical assistant|junior engineer|executive assistant|administrative officer|program(?:me)? officer|placement officer|manager|staff recruitment)\b/i;
 if(excluded.test(title))return false;
 return /\b(professor|faculty|lecturer|teaching|academic associate|research professor|professor of practice)\b/i.test(title);
}
function safeUrl(value){try{const u=new URL(value);return u.protocol==='https:'?u.href:null;}catch{return null;}}
function isSRD(o){return /\b(?:SRD|special recruitment(?: drives?| advertisements?)?|faculty recruitment special drive|backlog vacancies|backlog posts|backlog recruitment|reserved category recruitment)\b/i.test([o.title,o.description,o.eligibility,o.official_url].join(' ').replace(/[-_]/g,' '));}
for(const [key,name] of Object.entries({...categoryNames,srd:'SRD (Special Recruitment Drive)'})){const opt=el('option',name);opt.value=key;$('category').append(opt);}
async function load(){
 let errors=[];
 try{const r=await fetch('collection-health.json',{cache:'no-store'});if(r.ok){scanHealth=await r.json();noticeEvidence=Object.fromEntries(Object.entries(scanHealth.notices||{}).map(([url,v])=>[canonicalNotice(url),v]));}}catch{}
 try{const r=await fetch('collectors/sources.json',{cache:'no-store'});if(r.ok){sourceRegistry=await r.json();sourceNames=Object.fromEntries(sourceRegistry.map(s=>[s.id,s.name]));renderSources();}}catch{}
 if(apiBase&&cfg.publishableKey){
  try{
   const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),12000);
   let response;
   try{response=await fetch(apiBase+'/rest/v1/opportunities?select=id,title,category,location,description,eligibility,qualifications,experience_required,pay_details,published_at,deadline_at,official_url,source_identifier,organizations(name)&status=eq.verified&order=published_at.desc.nullslast&limit=1000',{headers:{apikey:cfg.publishableKey},signal:controller.signal});}finally{clearTimeout(timeout);}
   if(!response.ok)throw new Error('Supabase HTTP '+response.status);
   const data=await response.json();verified=Array.isArray(data)?data:[];
  }catch(e){errors.push('Verified listings unavailable: '+e.message);}
 }else errors.push('Supabase is not configured');
 if(errors.length){try{const snapshot=await fetch('verified-opportunities.json',{cache:'no-store'});if(snapshot.ok){const data=await snapshot.json();if(Array.isArray(data)){verified=data;errors.push('Using last published verified snapshot');}}}catch{}}
 try{
  const response=await fetch('pending-opportunities.json?v='+Date.now(),{cache:'no-store'});
  if(response.ok){const data=await response.json();pending=Array.isArray(data)?data:[];}
  else errors.push('Discovered listings not yet published');
 }catch(e){errors.push('Discovered listings unavailable: '+e.message);}
 const sources=Object.values(scanHealth?.sources||{}),unavailable=sources.filter(x=>x.status==='unavailable'||x.status==='failed').length,partial=sources.filter(x=>x.status==='partial').length;
 renderSources();
 const coverage=scanHealth?.configured_count?' · '+(scanHealth.processed_this_run??0)+'/'+scanHealth.configured_count+' sources processed in latest run':'';
 const last=scanHealth?.completed_at?new Date(scanHealth.completed_at).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'}):null;
 if($('scan-health'))$('scan-health').textContent=last?'Last collection: '+last+' IST · '+(sources.length-unavailable-partial)+' complete · '+partial+' partial · '+unavailable+' unavailable/failed'+coverage:'Collection health not yet published';
 $('status').textContent=errors.length?errors.join(' · '):'Listings loaded from published collection. Verify every notice before applying.';
 render();return errors;
}
function canonicalNotice(value){
 try{const u=new URL(value);u.hash='';u.hostname=u.hostname.replace(/^www\./,'');for(const k of [...u.searchParams.keys()])if(/^utm_|^(fbclid|gclid)$/i.test(k))u.searchParams.delete(k);u.searchParams.sort();return u.hostname+u.pathname.replace(/\/+$/,'')+u.search;}catch{return String(value||'');}
}
function uniqueListings(){
 const byUrl=new Map();
 for(const [items,status] of [[pending,'pending'],[verified,'verified']])for(const o of items){
  if(!o||!o.official_url)continue;
  const key=canonicalNotice(o.official_url),previous=byUrl.get(key)||{};
  const evidence=noticeEvidence[key];
  byUrl.set(key,{...previous,...Object.fromEntries(Object.entries(o).filter(([k,v])=>v!==null&&v!==undefined&&v!=='')),...(evidence?.deadline_at?{deadline_at:evidence.deadline_at}:{}),status});
 }
 return [...byUrl.values()];
}
const storageKey='opportunity-portal-personal-v1';
let localProfile={};try{localProfile=JSON.parse(localStorage.getItem('opportunity-portal-profile-v1')||'{}')||{};}catch{}
let cloudSession=null;
let personal={};try{personal=JSON.parse(localStorage.getItem(storageKey)||'{}')||{};}catch{}
const record=o=>personal[canonicalNotice(o.official_url)]||{};
function saveRecord(o,patch){const key=canonicalNotice(o.official_url);const next={...personal,[key]:{...record(o),...patch,modifiedAt:new Date().toISOString(),snapshot:o}};try{localStorage.setItem(storageKey,JSON.stringify(next));personal=next;render();}catch(e){alert('Unable to save changes in this browser: '+e.message);}}
let sourceNames={};
function sourceDisabled(o){
 const direct=sourceRegistry.find(s=>s.id===o.source_identifier);
 if(direct&&direct.enabled===false)return true;
 try{const host=new URL(o.official_url).hostname.replace(/^www\./,'');const matches=sourceRegistry.filter(s=>{const h=new URL(s.url).hostname.replace(/^www\./,'');return host===h||host.endsWith('.'+h);});return matches.length>0&&matches.every(s=>s.enabled===false);}catch{return false;}
}
function renderSources(){
 const root=$('source-list');if(!root)return;root.replaceChildren();
 const q=($('source-search')?.value||'').trim().toLowerCase();
 const enabled=sourceRegistry.filter(s=>s.enabled!==false).length;
 $('source-count').textContent=enabled+' enabled / '+sourceRegistry.length+' configured';
 for(const s of sourceRegistry.filter(s=>[s.name,s.id,s.url,s.category].join(' ').toLowerCase().includes(q)).sort((a,b)=>a.name.localeCompare(b.name))){
  const tr=el('tr');const name=el('td',s.name);name.append(el('div',s.id,'table-sub'));const site=el('a','Official source');const url=safeUrl(s.url);if(url){site.href=url;site.target='_blank';site.rel='noopener noreferrer';}name.append(site);const host=el('td',new URL(s.url).hostname.replace(/^www\./,''));const status=el('td',s.enabled===false?'Disabled':'Enabled');const health=scanHealth?.sources?.[s.id];if(health&&s.enabled!==false)status.append(el('div',health.status+' · '+(health.count??'–')+' found','table-sub'));const copy=el('button','Copy ID');copy.type='button';copy.addEventListener('click',async()=>{try{await navigator.clipboard.writeText(s.id);copy.textContent='Copied';}catch{prompt('Source ID',s.id);}});const action=el('td');action.append(copy);tr.append(name,host,status,action);root.append(tr);
 }
}
function organization(o){return o.organizations?.name||o.organization_name||o.organization||sourceNames[o.source_identifier]||canonicalNotice(o.official_url).split('/')[0].split('?')[0]||'Organization not specified';}
function driveKey(o){
 if(o.category!=='academic')return null;
 const host=canonicalNotice(o.official_url).split('/')[0].split('?')[0];
 const number=noticeEvidence[canonicalNotice(o.official_url)]?.advertisement_number||String(o.title||'').match(/\b(?:advt\.?|advertisement|notification)\s*(?:no\.?|number|#)\s*[:\-]?\s*([A-Z0-9]+(?:[\/_-][A-Z0-9]+)+)/i)?.[1];
 if(!number||!/\d/.test(number)||!/[\/_-]/.test(number))return null;
 return host+'|'+(isSRD(o)?'srd':'regular')+'|'+number.toUpperCase().replace(/\s/g,'');
}
function groupDrives(rows){
 const groups=new Map();
 for(const o of rows){
  const key=driveKey(o)||canonicalNotice(o.official_url);
  const old=groups.get(key);
  if(!old){groups.set(key,{...o,related_notices:[]});continue;}
  const score=x=>(x.status==='verified'?4:0)+(dateOf(x.deadline_at)?2:0)+(x.qualifications?1:0);
  if(score(o)>score(old)){groups.set(key,{...o,related_notices:[old,...old.related_notices]});}
  else old.related_notices.push(o);
 }
 return [...groups.values()];
}
function profileAssessment(o){
 const text=[o.title,o.qualifications,o.eligibility,o.experience_required].join(' ');
 const notes=[];let shortfall=false;
 const experience=String(o.experience_required||'');
 const match=experience.match(/(?:minimum(?: of)?|at least|not less than)\s+(\d+(?:\.\d+)?)\s+years?/i);
 if(match){const post=/post[- ]?ph\.?\s*d\.?|after (?:the )?ph\.?\s*d\.?/i.test(experience);const value=post?localProfile.postPhd:localProfile.total;const required=Number(match[1]);if(value!==undefined&&value!==null){shortfall=Number(value)<required;notes.push((post?'Post-PhD':'Total')+' experience: '+value+' years entered; '+required+' years stated as minimum. Confirm qualifying experience and alternate routes.');}}
 if(localProfile.phd===true&&/\b(?:ph\.?\s*d\.?|doctorate|doctoral degree)\b/i.test(text))notes.push('Doctorate entered in your local profile');
 if(focusTerms.test(text))notes.push('Relevant discipline or expertise mentioned');
 if(/\b(?:ph\.?\s*d\.?|doctorate|doctoral degree)\b/i.test(text))notes.push('Doctoral qualification mentioned; confirm required discipline');
 if(/\b(?:deputation|analogous post|pay level|regular service)\b/i.test(text))notes.push('Check service, pay level and proper-channel conditions');
 if(isSRD(o))notes.push('Check category certificate and reservation conditions');
 if(/\b(?:years? of|years? experience|post.ph\.?d|minimum experience)\b/i.test(text))notes.push('Compare exact qualifying experience and cut-off date');
 if(/\b(?:age limit|upper age|maximum age)\b/i.test(text))notes.push('Verify age limit and applicable relaxations');
 if(o.category==='international')notes.push('Verify nationality, language and professional experience requirements');
 if(!o.qualifications&&!o.eligibility&&!o.experience_required)return {label:'Eligibility unverified',notes};
 return {label:shortfall?'Possible experience shortfall; review alternatives':'Potential match; verify conditions',notes};
}
function noticeState(o){const r=record(o);if(r.notice)return r.notice;if(noticeEvidence[canonicalNotice(o.official_url)]?.state==='closed')return 'closed';if(canonicalNotice(o.official_url)==='iimidr.ac.in/advertisement-for-faculty-positions'&&isSRD(o))return 'closed';if(expired(o))return 'closed';if(dateOf(o.deadline_at))return 'dated';if(noticeEvidence[canonicalNotice(o.official_url)]?.state==='rolling')return 'rolling';if(/\brolling\b|throughout the year|open until filled/i.test([o.title,o.description,o.eligibility].join(' ')))return 'rolling';return dateOf(o.deadline_at)?'dated':'unknown';}
function personalSelect(o,values,value,handler,label){const select=el('select');select.setAttribute('aria-label',label);for(const [v,t] of values){const opt=el('option',t);opt.value=v;select.append(opt);}select.value=value;select.addEventListener('change',()=>handler(select.value));return select;}
function ranchiArchive(o){
 const key=canonicalNotice(o.official_url);
 if(!key.startsWith('iimranchi.ac.in/'))return false;
 if(/interview schedule|announcement of seminar/i.test(o.title||''))return true;
 if(o.category!=='academic'||!/faculty positions|faculty recruitment/i.test(o.title||''))return false;
 if(/visiting faculty/i.test(o.title||'')||dateOf(o.deadline_at)&&!expired(o)||noticeState(o)==='rolling')return false;
 const month=key.match(/\/career\/(\d{4})\/(\d{2})\//);
 return !!month&&month[1]+month[2]<'202611'&&!dateOf(o.deadline_at);
}
function render(){
 const q=$('search').value.trim().toLowerCase(),cat=$('category').value,deadline=$('deadline').value,sort=$('sort').value;
 const view=$('application-view').value;
 for(const tab of document.querySelectorAll('[data-record-view]'))tab.setAttribute('aria-pressed',String(tab.dataset.recordView===view));
 const all=new Map(uniqueListings().map(o=>[canonicalNotice(o.official_url),o]));
 for(const [key,r] of Object.entries(personal))if(r.snapshot&&!all.has(key))all.set(key,r.snapshot);
 const appliedDrives=new Set([...all.values()].filter(o=>record(o).application==='applied').map(driveKey).filter(Boolean));
 let rows=[...all.values()].filter(o=>{
  const r=record(o),state=r.application||'not-applied';
  if(excludedOpportunity(o)&&state!=='applied')return false;
  if(view==='removed'){if(!r.removed)return false;}else if(r.removed)return false;
  if(view==='applied'&&state!=='applied')return false;
  if(view==='skipped'&&state!=='skipped')return false;
  if(view==='active'&&(state!=='not-applied'||noticeState(o)==='closed'||(!r.manual&&(ranchiArchive(o)||appliedDrives.has(driveKey(o))))))return false;
  if(view==='active'&&!r.manual&&canonicalNotice(o.official_url)==='iimranchi.ac.in/careers'&&[...all.values()].some(x=>canonicalNotice(x.official_url)==='iimranchi.ac.in/career/2026/11/26506'||canonicalNotice(x.official_url)==='iimranchi.ac.in/career/2026/11/26141'))return false;
  if(view==='closed'&&noticeState(o)!=='closed')return false;
  if(view==='active'&&!r.manual&&(sourceDisabled(o)||!academicTeachingRole(o)||!relevantToFocus(o)))return false;
  if(cat==='srd'?!isSRD(o):cat&&o.category!==cat)return false;
  if(q&&![o.title,organization(o),o.location,o.description,o.eligibility,o.qualifications,o.experience_required,o.pay_details].join(' ').toLowerCase().includes(q))return false;
  if(deadline==='active'&&noticeState(o)==='closed')return false;
  const days=o.deadline_at?Math.ceil((new Date(o.deadline_at).getTime()-Date.now())/86400000):null;
  if(deadline==='soon'&&(days===null||days<0||days>14))return false;
  return true;
 });
 if(view==='active')rows=groupDrives(rows);
 rows.sort((a,b)=>sort==='organization'?organization(a).localeCompare(organization(b)):sort==='title'?String(a.title).localeCompare(String(b.title)):sort==='deadline'?(dateOf(a.deadline_at)?.getTime()??Infinity)-(dateOf(b.deadline_at)?.getTime()??Infinity):(dateOf(b.published_at)?.getTime()??0)-(dateOf(a.published_at)?.getTime()??0));
 $('results-summary').textContent=rows.length+' relevant listings · focused on IT, AI, analytics, scientific deputation and policy advisory roles';
 const root=$('categories');root.replaceChildren();
 if(!rows.length){root.append(el('p','No listings match the current filters, or the discovery snapshot has not been published.','empty'));return;}
 const table=el('table',undefined,'opportunity-table'),head=el('thead'),header=el('tr');
 for(const name of ['Institution / position','Eligibility / experience','Pay','Last date / deadline','Application status',''])header.append(el('th',name));
 head.append(header);table.append(head);
 const body=el('tbody');
 for(const [index,o] of rows.entries()){
  const tr=el('tr');
  const title=el('td');title.append(el('strong',organization(o)));const url=safeUrl(o.official_url),position=el(url?'a':'div',o.title||'Untitled advertisement','position-link');if(url){position.href=url;position.target='_blank';position.rel='noopener noreferrer';position.title='Open official advertisement';}title.append(position);
  title.append(el('div',[categoryNames[o.category]||o.category,isSRD(o)?'SRD':null,o.location,o.status!=='verified'?'Unverified':null].filter(Boolean).join(' · '),'table-sub'));
  if(o.description){const details=el('details');details.append(el('summary','Details'),el('p',o.description));title.append(details);}
  if(o.related_notices?.length){const related=el('details');related.append(el('summary','Related official notices ('+o.related_notices.length+')'));for(const n of o.related_notices){const link=el('a',n.title||'Official notice');if(safeUrl(n.official_url)){link.href=n.official_url;link.target='_blank';link.rel='noopener noreferrer';const line=el('div');line.append(link);related.append(line);}}title.append(related);}
  tr.append(title);
  const eligibility=el('td',o.eligibility||o.qualifications||'See advertisement');
  if(o.experience_required)eligibility.append(el('div','Experience: '+o.experience_required,'table-sub'));
  if(o.eligibility&&o.qualifications)eligibility.append(el('div',o.qualifications,'table-sub'));
  const assessment=profileAssessment(o);const assessmentDetails=el('details');assessmentDetails.append(el('summary',assessment.label),el('p',assessment.notes.join('. ')||'Check official eligibility criteria.'));eligibility.append(assessmentDetails);
  const due=el('td');const ns=noticeState(o);due.className='due-'+ns;due.append(el('div',dateOf(o.deadline_at)?new Intl.DateTimeFormat('en-IN',{day:'2-digit',month:'short',year:'numeric',timeZone:canonicalNotice(o.official_url).startsWith('careers.un.org/')?'America/New_York':canonicalNotice(o.official_url).startsWith('jobs.itu.int/')?'Europe/Zurich':/\.in(?:\/|$)/i.test(canonicalNotice(o.official_url))?'Asia/Kolkata':'UTC'}).format(dateOf(o.deadline_at)):ns==='rolling'?'Rolling':ns==='closed'?'Closed (date unavailable)':'Deadline not yet verified'),personalSelect(o,[['','Automatic'],['rolling','Rolling'],['closed','Closed'],['unknown','Unknown']],record(o).notice||'',v=>saveRecord(o,{notice:v}),'Deadline status'));if(ns==='closed'&&dateOf(o.deadline_at))due.append(el('div','Closed','table-sub'));tr.append(eligibility,el('td',o.pay_details||'See advertisement'),due);
  
  const action=el('td'),r=record(o);action.append(personalSelect(o,[['not-applied','Not applied'],['applied','Applied'],['skipped','Skipped']],r.application||'not-applied',v=>saveRecord(o,{application:v}),'Application status'));const remove=el('button',r.removed?'↶':'×','remove-record');remove.title=r.removed?'Restore record':'Remove record';remove.setAttribute('aria-label',remove.title);remove.type='button';remove.disabled=!r.removed&&r.application==='applied';remove.addEventListener('click',()=>saveRecord(o,{removed:!r.removed}));const removeCell=el('td');removeCell.append(remove);tr.append(action,removeCell);body.append(tr);
 }
 table.append(body);root.append(table);
}
for(const id of ['search','category','deadline','sort','application-view'])$(id).addEventListener(id==='search'?'input':'change',render);
for(const tab of document.querySelectorAll('[data-record-view]'))tab.addEventListener('click',()=>{$('application-view').value=tab.dataset.recordView;$('deadline').value='all';render();});
$('manual-add').addEventListener('submit',e=>{
 e.preventDefault();
 const url=safeUrl($('manual-url').value.trim());if(!url){alert('Enter a valid HTTPS advertisement URL.');return;}
 const key=canonicalNotice(url),existing=uniqueListings().find(o=>canonicalNotice(o.official_url)===key)||personal[key]?.snapshot;
 const o=existing||{official_url:url,title:$('manual-title').value.trim(),organization_name:$('manual-org').value.trim(),category:$('manual-category').value,status:'pending'};
 const state=existing&&record(existing).application==='applied'?'applied':$('manual-state').value;
 $('application-view').value=state==='not-applied'?'all':state;
 $('search').value='';$('category').value='';$('deadline').value='all';
 saveRecord(o,{manual:true,removed:false,application:state});
 $('manual-add').reset();$('manual-panel').open=false;
});
$('export-records').addEventListener('click',()=>{
 const rows=[['Organization','Position','Category','Deadline','Application status','Removed','URL']];
 const all=new Map(uniqueListings().map(o=>[canonicalNotice(o.official_url),o]));
 for(const [key,r] of Object.entries(personal))if(r.snapshot&&!all.has(key))all.set(key,r.snapshot);
 for(const o of all.values()){const r=record(o);rows.push([organization(o),o.title,o.category,o.deadline_at||noticeState(o),r.application||'not-applied',r.removed?'Yes':'No',o.official_url]);}
 const csv=rows.map(row=>row.map(v=>{let t=String(v??'');if(/^[=+@\-\t\r]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';}).join(',')).join('\r\n');
 const url=URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='opportunity-records.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
});
$('backup-records').addEventListener('click',()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(personal,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='opportunity-personal-backup.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});
$('source-search')?.addEventListener('input',renderSources);
$('restore-records')?.addEventListener('change',async e=>{
 const file=e.target.files?.[0];if(!file)return;
 try{
  if(file.size>5000000)throw new Error('Backup file is too large');
  const raw=JSON.parse(await file.text());
  if(!raw||typeof raw!=='object'||Array.isArray(raw))throw new Error('Invalid backup');
  const merged={...personal};let added=0;
  for(const [key,r] of Object.entries(raw)){
   if(!r||typeof r!=='object'||!r.snapshot||!safeUrl(r.snapshot.official_url)||key!==canonicalNotice(r.snapshot.official_url)||!['not-applied','applied','skipped',undefined].includes(r.application))continue;
   if(Object.hasOwn(merged,key))continue;
   merged[key]={application:r.application||'not-applied',removed:r.removed===true,manual:r.manual===true,notice:['rolling','closed','unknown'].includes(r.notice)?r.notice:'',snapshot:r.snapshot};added++;
  }
  localStorage.setItem(storageKey,JSON.stringify(merged));personal=merged;render();alert(added+' personal records restored. Existing decisions preserved.');
 }catch(err){alert('Could not restore backup: '+err.message);}finally{e.target.value='';}
});
function cloudStatus(message){$('cloud-status').textContent=message;}
async function cloudRequest(path,options={}){
 if(!apiBase||!cfg.publishableKey)throw new Error('Supabase configuration unavailable');
 const response=await fetch(apiBase+path,{...options,headers:{apikey:cfg.publishableKey,'Content-Type':'application/json',...(cloudSession?{Authorization:'Bearer '+cloudSession.access_token}:{}),...(options.headers||{})}});
 if(!response.ok){const error=await response.json().catch(()=>({}));throw new Error(error.error_description||error.message||error.error||('HTTP '+response.status));}
 const body=await response.text();return body?JSON.parse(body):null;
}
$('profile-form')?.addEventListener('submit',e=>{
 e.preventDefault();
 localProfile={phd:$('profile-phd').checked,total:$('profile-total').value===''?null:Number($('profile-total').value),postPhd:$('profile-postphd').value===''?null:Number($('profile-postphd').value)};
 localStorage.setItem('opportunity-portal-profile-v1',JSON.stringify(localProfile));render();$('profile-message').textContent='Profile saved in this browser.';
});
if($('profile-form')){$('profile-phd').checked=localProfile.phd===true;$('profile-total').value=localProfile.total??'';$('profile-postphd').value=localProfile.postPhd??'';}
$('cloud-login')?.addEventListener('submit',async e=>{
 e.preventDefault();const email=$('cloud-email').value.trim(),password=$('cloud-password').value;
 $('cloud-password').value='';cloudSession=null;cloudStatus('Signing in…');
 try{
  const session=await cloudRequest('/auth/v1/token?grant_type=password',{method:'POST',body:JSON.stringify({email,password})});
  if(!session?.access_token||!session?.user?.id)throw new Error('Incomplete authentication response');
  cloudSession=session;$('cloud-sync').disabled=false;$('cloud-refresh').disabled=false;$('cloud-signout').disabled=false;cloudStatus('Signed in. Select Sync personal records to merge your history, or Start discovery.');
 }catch(err){cloudStatus('Sign-in failed: '+err.message);}
});
$('cloud-signout')?.addEventListener('click',()=>{cloudSession=null;$('cloud-sync').disabled=true;$('cloud-refresh').disabled=true;$('cloud-signout').disabled=true;cloudStatus('Signed out locally. Personal browser records remain.');});
$('cloud-sync')?.addEventListener('click',async()=>{
 if(!cloudSession)return;
 if(!confirm('Sync this browser’s personal records with your signed-in private account? Newer dated edits take precedence. Untimed conflicts keep the cloud copy.'))return;
 const button=$('cloud-sync');button.disabled=true;
 try{
  const uid=cloudSession.user.id;
  const remote=await cloudRequest('/rest/v1/portal_personal_records?select=record_key,record&user_id=eq.'+encodeURIComponent(uid)+'&limit=1000');
  const merged={...personal};
  for(const row of remote){
   const r=row.record,key=row.record_key;
   if(!r?.snapshot||key!==canonicalNotice(r.snapshot.official_url)||!safeUrl(r.snapshot.official_url))continue;
   const local=merged[key];if(!local||String(r.modifiedAt||'')>=String(local.modifiedAt||''))merged[key]=r;
  }
  const rows=Object.entries(merged).filter(([key,r])=>r?.snapshot&&safeUrl(r.snapshot.official_url)&&key===canonicalNotice(r.snapshot.official_url)).map(([record_key,record])=>({user_id:uid,record_key,record}));
  for(let i=0;i<rows.length;i+=50)await cloudRequest('/rest/v1/portal_personal_records?on_conflict=user_id,record_key',{method:'POST',headers:{Prefer:'resolution=merge-duplicates,return=minimal'},body:JSON.stringify(rows.slice(i,i+50))});
  localStorage.setItem(storageKey,JSON.stringify(merged));personal=merged;render();cloudStatus('Private records synchronized: '+rows.length+'.');
 }catch(err){cloudStatus('Sync unavailable: '+err.message+'. Existing browser records were retained.');}
 finally{button.disabled=!cloudSession;}
});
$('cloud-refresh')?.addEventListener('click',async()=>{
 if(!cloudSession)return;const button=$('cloud-refresh');button.disabled=true;
 try{const result=await cloudRequest('/functions/v1/portal-refresh',{method:'POST',body:'{}'});cloudStatus(result.message||'Discovery requested.');}
 catch(err){cloudStatus('Could not start discovery: '+err.message);}
 finally{button.disabled=!cloudSession;}
});
const refresh=$('refresh-results');
if(refresh){refresh.addEventListener('click',async()=>{
 refresh.disabled=true;
 const priorKeys=new Set(uniqueListings().map(o=>canonicalNotice(o.official_url)));
 const previousLabel=refresh.textContent;
 refresh.textContent='Refreshing…';
 $('status').textContent='Checking for newly published listings…';
 try{
  const errors=await load();
  const updated=uniqueListings().filter(o=>!priorKeys.has(canonicalNotice(o.official_url))).length;
  if(!errors.length)$('status').textContent=updated?updated+' newly published listings loaded.':'Published listings reloaded. This does not start a new collection.';
 }catch(e){$('status').textContent='Unable to refresh listings: '+e.message;}
 finally{refresh.disabled=false;refresh.textContent=previousLabel;}
 });}
window.addEventListener('focus',()=>{load().catch(()=>{});});
load().catch(e=>{$('status').textContent='Unable to initialize listings: '+e.message;});
