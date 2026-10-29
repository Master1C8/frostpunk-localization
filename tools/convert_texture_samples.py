#!/usr/bin/env python3
"""Convert three verified single-mip DXT5 samples, preserving source bytes.
Refuses unknown formats/layouts rather than applying the old square-image heuristic.
"""
from pathlib import Path
import io
import json
import struct
from PIL import Image
from frostpunk_assets import Zstd, digest, write_json
ROOT=Path(__file__).resolve().parents[1]
NAMES=['tutorial/tech_tree_tutorial.texture','ui/menu/logo_menu_sat.texture','ui/menu/endless/archives/old_photo_shakespeares.texture']

def main():
 inventory=[json.loads(l) for l in (ROOT/'localization/discovery/resources.jsonl').open()]
 codec=Zstd();report=[]
 for name in NAMES:
  r=next(x for x in inventory if x['archive']=='textures-s3' and x['name']==name)
  p=ROOT/'localization/assets/textures-s3'/(name+'.zst')
  data=codec.decompress(p.read_bytes(),r['uncompressedBytes'])
  w,h,fmt,mips=struct.unpack_from('<4I',data)
  size=((w+3)//4)*((h+3)//4)*16
  assert fmt==int.from_bytes(b'DXT5','little') and mips==1 and w>0 and h>0
  assert struct.unpack_from('<HHI',data,16)==(w,h,size)
  assert len(data)==144+size, 'Unknown texture header/body layout'
  header=[124,0x81007,h,w,size,0,1]+[0]*11+[32,4,fmt,0,0,0,0,0]+[0x1000,0,0,0,0]
  assert len(header)==31
  dds=b'DDS '+struct.pack('<31I',*header)+data[144:]
  out=ROOT/'localization/converted'/name
  out.parent.mkdir(parents=True,exist_ok=True)
  out.with_suffix('.dds').write_bytes(dds)
  image=Image.open(io.BytesIO(dds));image.load();assert image.size==(w,h)
  image.save(out.with_suffix('.png'))
  report.append({'source':str(p.relative_to(ROOT)),'sourceDecodedSha256':digest(data),'dimensions':[w,h],
    'sourceHeaderBytes':144,'format':'DXT5','mipCount':1,'ddsPayloadUnchanged':dds[128:]==data[144:],
    'dds':str(out.with_suffix('.dds').relative_to(ROOT)),'ddsSha256':digest(dds),
    'png':str(out.with_suffix('.png').relative_to(ROOT)),'pngSha256':digest(out.with_suffix('.png').read_bytes()),
    'decodedMode':image.mode,'visualReview':'not-run','reinsertion':'not-run'})
 write_json(ROOT/'localization/discovery/texture-conversion-samples.json',report)
 print('Decoded three source textures to DDS/PNG; dimensions and original DXT5 payload verified. No visual or reinsertion acceptance claimed.')
if __name__=='__main__':main()
