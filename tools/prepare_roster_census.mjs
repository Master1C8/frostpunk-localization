import fs from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
const require=createRequire('/Users/antonkrutov/Desktop/SiteForMods/package.json');
const {getEncoding}=require('js-tiktoken');
const enc=getEncoding('o200k_base');
const root=path.resolve(path.dirname(new URL(import.meta.url).pathname),'..');
const sourcePath=path.join(root,'localization/source/english-occurrences.jsonl');
const raw=fs.readFileSync(sourcePath,'utf8');
const rows=raw.trimEnd().split('\n').map(line=>JSON.parse(line));
const out=path.join(root,'localization/glossary/readiness/2026-10-29');
const packetsDir=path.join(out,'packets');
if(fs.existsSync(out)) throw new Error('Census snapshot already exists; reconcile its identity instead of overwriting it.');
fs.mkdirSync(packetsDir,{recursive:true});
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const inputHash=sha(raw);
const included=rows.filter(r=>r.value.length>0 && r.key!=='CREDITS');
const excluded=rows.filter(r=>r.value.length===0 || r.key==='CREDITS');
const manifest=[];
let batch=[],sum=0;
function flush(){
 if(!batch.length)return;
 const groups=[];
 for(const row of batch){
  const split=row.key.lastIndexOf('/')+1;
  const prefix=row.key.slice(0,split),suffix=row.key.slice(split);
  if(!groups.length || groups.at(-1).prefix!==prefix)groups.push({prefix,rows:[]});
  groups.at(-1).rows.push([row.ordinal,suffix,row.value,row.role]);
 }
 const packet={schemaVersion:1,sourceSha256:inputHash,legend:'Each row is [English ordinal, key suffix, original complete value, recorded role]. Reconstruct key as group prefix + suffix. No prose is truncated. This is a read packet, not editorial acceptance.',groups};
 const body=JSON.stringify(packet);
 const tokens=enc.encode(body).length;
 if(tokens>6000)throw new Error('Packet exceeds the complete-read cap: '+tokens);
 const name=String(manifest.length+1).padStart(4,'0')+'.json';
 fs.writeFileSync(path.join(packetsDir,name),body+'\n');
 manifest.push({file:'packets/'+name,sha256:sha(body+'\n'),rows:batch.length,firstId:batch[0].id,lastId:batch.at(-1).id,tokens,status:'not-read'});
 batch=[];sum=0;
}
for(const row of included){
 const rowTokens=enc.encode(JSON.stringify([row.ordinal,row.key,row.value,row.role])).length;
 if(batch.length && sum+rowTokens>3900)flush();
 batch.push(row);sum+=rowTokens;
}
flush();
// Verify the prepared representation restores every included ordered row exactly.
const restored=[];
for(const m of manifest){const p=JSON.parse(fs.readFileSync(path.join(out,m.file),'utf8'));for(const g of p.groups)for(const [ordinal,suffix,value,role] of g.rows)restored.push([ordinal,g.prefix+suffix,value,role]);}
if(JSON.stringify(restored)!==JSON.stringify(included.map(r=>[r.ordinal,r.key,r.value,r.role])))throw new Error('Census representation lost source identity/content.');
const report={schemaVersion:1,scope:'Read-only source/roster-readiness census preparation; not completed semantic review.',source:'localization/source/english-occurrences.jsonl',sourceSha256:inputHash,sourceRows:rows.length,includedRows:included.length,excluded:excluded.map(r=>({id:r.id,key:r.key,reason:r.key==='CREDITS'?'Credits/legal names block; not a character dialogue roster.':'Empty value.'})),tokenizer:{package:'js-tiktoken',version:JSON.parse(fs.readFileSync('/Users/antonkrutov/Desktop/SiteForMods/node_modules/js-tiktoken/package.json','utf8')).version,encoding:'o200k_base'},representation:'Compact JSON groups sharing a key prefix; complete original values, roles and ordinals retained.',packetCount:manifest.length,packetTokens:manifest.reduce((n,p)=>n+p.tokens,0),minPacketTokens:Math.min(...manifest.map(p=>p.tokens)),maxPacketTokens:Math.max(...manifest.map(p=>p.tokens)),restorationVerified:true,semanticReadStatus:'not-run',sourceGlossaryEdited:false,packets:manifest};
fs.writeFileSync(path.join(out,'inventory.json'),JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify({sourceRows:rows.length,includedRows:included.length,excluded:excluded.length,packets:manifest.length,tokens:report.packetTokens,minTokens:report.minPacketTokens,maxTokens:report.maxPacketTokens,restorationVerified:true}));
