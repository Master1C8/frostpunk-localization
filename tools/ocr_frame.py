#!/usr/bin/env python3
"""Local OCR through the existing Oculix Tesseract library; no translation/model calls."""
import argparse
import ctypes as C
import csv
import io
import json
from pathlib import Path
import sys
from PIL import Image
base=Path('/Users/antonkrutov/.cache/legerix/5.5.0')
C.CDLL(str(base/'darwin-aarch64/libleptonica.6.dylib'),mode=C.RTLD_GLOBAL)
lib=C.CDLL(str(base/'darwin-aarch64/libtesseract.5.dylib'))
for name,restype,argtypes in [
 ('TessBaseAPICreate',C.c_void_p,[]),('TessBaseAPIInit3',C.c_int,[C.c_void_p,C.c_char_p,C.c_char_p]),
 ('TessBaseAPIRecognize',C.c_int,[C.c_void_p,C.c_void_p]),
 ('TessBaseAPISetPageSegMode',None,[C.c_void_p,C.c_int]),
 ('TessBaseAPISetImage',None,[C.c_void_p,C.c_void_p,C.c_int,C.c_int,C.c_int,C.c_int]),
 ('TessBaseAPIGetTsvText',C.c_void_p,[C.c_void_p,C.c_int]),('TessDeleteText',None,[C.c_void_p]),('TessBaseAPIDelete',None,[C.c_void_p])]:
 fn=getattr(lib,name);fn.restype=restype;fn.argtypes=argtypes
parser=argparse.ArgumentParser();parser.add_argument('image');parser.add_argument('--crop',type=int,nargs=4);parser.add_argument('--threshold',type=int);parser.add_argument('--psm',type=int,default=11);args=parser.parse_args()
image=Image.open(args.image).convert('RGB');origin=(0,0)
if args.crop:
 x,y,w,h=args.crop;origin=(x,y);image=image.crop((x,y,x+w,y+h))
if args.threshold is not None:image=image.convert('L').point(lambda v:0 if v>args.threshold else 255).convert('RGB')
pixels=image.tobytes();api=lib.TessBaseAPICreate()
assert lib.TessBaseAPIInit3(api,str(base/'tessdata').encode(),b'eng')==0
lib.TessBaseAPISetPageSegMode(api,args.psm)
lib.TessBaseAPISetImage(api,pixels,image.width,image.height,3,image.width*3)
assert lib.TessBaseAPIRecognize(api,None)==0
ptr=lib.TessBaseAPIGetTsvText(api,0)
assert ptr
text=C.string_at(ptr).decode('utf8');lib.TessDeleteText(ptr);lib.TessBaseAPIDelete(api)
words=[]
fields=['level','page_num','block_num','par_num','line_num','word_num','left','top','width','height','conf','text']
reader=csv.DictReader(io.StringIO(text),fieldnames=None if text.startswith('level\t') else fields,delimiter='\t',quoting=csv.QUOTE_NONE)
for row in reader:
 if row.get('text','').strip():
  words.append({'text':row['text'],'confidence':float(row['conf']),'left':int(row['left'])+origin[0],'top':int(row['top'])+origin[1],'width':int(row['width']),'height':int(row['height']),'block':int(row['block_num']),'paragraph':int(row['par_num']),'line':int(row['line_num'])})
print(json.dumps({'width':image.width,'height':image.height,'words':words},ensure_ascii=False,indent=2))
