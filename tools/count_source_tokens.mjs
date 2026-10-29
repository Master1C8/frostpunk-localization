import fs from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
const require=createRequire('/Users/antonkrutov/Desktop/SiteForMods/package.json');
const {getEncoding}=require('js-tiktoken');
const packagePath='/Users/antonkrutov/Desktop/SiteForMods/node_modules/js-tiktoken/package.json';
const pkg=JSON.parse(fs.readFileSync(packagePath,'utf8'));
const root=path.resolve(path.dirname(new URL(import.meta.url).pathname),'..');
const p=path.join(root,'localization/source/english-occurrences.jsonl');
const input=fs.readFileSync(p,'utf8');
const rows=input.trimEnd().split('\n').map(x=>JSON.parse(x));
const enc=getEncoding('o200k_base');
const countText=rs=>enc.encode(rs.map(x=>x.value).join('\n')).length;
const candidates=rows.filter(x=>['display','mixed'].includes(x.role));
const distinct=[...new Map(candidates.map(x=>[x.value,x])).values()];
const report={schemaVersion:1,tokenizer:`js-tiktoken ${pkg.version}`,encoding:'o200k_base',
  representation:'Decoded original LANG values joined by one LF, in original occurrence order; exact distinct view keeps first occurrence.',
  inputSha256:createHash('sha256').update(input).digest('hex'),
  allStoredValueTokens:countText(rows),displayCandidateValueTokens:countText(candidates),exactDistinctCandidateValueTokens:countText(distinct),
  sourceVolumeOnly:true,modelRequestUsage:'not inferred',glossaryTokens:'not prepared',rulesAndContext:'not included',
  dependencyPackageSha256:createHash('sha256').update(fs.readFileSync(packagePath)).digest('hex')};
fs.writeFileSync(path.join(root,'localization/source/tokens.json'),JSON.stringify(report,null,2)+'\n');
console.log(report);
