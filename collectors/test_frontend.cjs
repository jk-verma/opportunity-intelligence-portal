const fs=require('node:fs');
const assert=require('node:assert/strict');
const {URL}=require('node:url');
const code=fs.readFileSync('app.js','utf8');
const cutoff=code.indexOf("for(const id of ['search'");
assert.ok(cutoff>0,'Frontend test setup marker missing');
const node=()=>({append(){},setAttribute(){},addEventListener(){},replaceChildren(){}});
const tests=new Function('window','document','localStorage','URL','assert',code.slice(0,cutoff)+
  "\nsourceRegistry=[{id:'test',name:'Test',url:'https://example.edu/recruitment',enabled:false}];"+
  "\nassert.equal(sourceDisabled({source_identifier:'test',official_url:'https://example.edu/notice'}),true);"+
  "\nassert.equal(sourceDisabled({official_url:'https://jobs.example.edu/notice'}),true);"+
  "\nassert.equal(sourceDisabled({official_url:'https://other.edu/notice'}),false);"+
  "\nsourceRegistry.push({id:'other',url:'https://example.edu/another',enabled:true});"+
  "\nassert.equal(sourceDisabled({official_url:'https://example.edu/notice'}),false);"+
  "\nassert.equal(noticeState({official_url:'https://example.edu/job',description:'Applications accepted throughout the year'}),'rolling');"+
  "\nassert.equal(noticeState({official_url:'https://example.edu/job',deadline_at:'2000-01-01T00:00:00Z'}),'closed');"+
  "\nassert.equal(noticeState({official_url:'https://example.edu/job'}),'unknown');"+
  "\npending=[{official_url:'https://www.example.edu/job/?utm_source=mail',title:'Test',category:'academic'}];"+
  "\nverified=[{official_url:'https://example.edu/job',title:'Test verified',category:'academic'}];"+
  "\nassert.equal(uniqueListings().length,1);assert.equal(uniqueListings()[0].status,'verified');"+
  "\nassert.notEqual(canonicalNotice('https://example.edu/job?id=1'),canonicalNotice('https://example.edu/job?id=2'));"+
  "\nassert.equal(groupDrives([{category:'academic',title:'Faculty Advertisement No. 12/2026',official_url:'https://example.edu/a'},{category:'academic',title:'Faculty Advertisement No. 12/2026',official_url:'https://example.edu/b'}]).length,1);"+
  "\nassert.equal(groupDrives([{category:'academic',title:'Faculty Advertisement No. 12/2026',official_url:'https://example.edu/a'},{category:'academic',title:'SRD Faculty Advertisement No. 12/2026',official_url:'https://example.edu/b'}]).length,2);"+
  "\nassert.equal(isSRD({title:'Faculty Recruitment Special Drive'}),true);");
tests({OPPORTUNITY_PORTAL_CONFIG:{}},{createElement:node,getElementById:node},{getItem:()=>null},URL,assert);
console.log('Frontend regression checks passed.');
