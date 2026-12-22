"""Independently seekable JPEGs and compressed, periodically anchored traces."""
from __future__ import annotations
import gzip
import json
import os
from pathlib import Path

from PIL import Image


def dumps(obj):
    return json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(',',':'))


def save(path,obj):
    path=Path(path)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(dumps(obj),encoding='utf8')
    os.replace(tmp,path)


class TraceWriter:
    def __init__(self,path):
        self.file=gzip.open(path,'wt',encoding='utf8',compresslevel=3)
        self.before={}
        self.count=0

    def add(self,frame):
        # Encode the brain separately so unchanged fields need not be duplicated.
        flat={**frame}
        for key,val in flat.pop('brain',{}).items():
            flat['.'+key]=val
        if self.count%70==0:
            data={'full':flat}
        else:
            data={'diff':{k:v for k,v in flat.items() if k not in self.before or self.before[k]!=v}}
            removed = self.before.keys() - flat.keys()
            if removed:
                data['remove'] = sorted(removed)
        self.file.write(dumps(data)+'\n')
        self.before=flat
        self.count+=1

    def close(self):
        self.file.close()


def read_trace(path, *, decode=json.loads):
    with gzip.open(path,'rt',encoding='utf8') as src:
        flat={}
        for line in src:
            record=decode(line)
            if 'full' in record:
                flat=record['full']
            else:
                for name in record.get('remove', ()):
                    flat.pop(name, None)
                flat.update(record['diff'])
            a={k:v for k,v in flat.items() if not k.startswith('.')}
            if '.goal' in flat:
                a['brain']={k[1:]:v for k,v in flat.items() if k.startswith('.')}
            yield a


class Footage:
    def __init__(self,folder,who):
        self.path=folder/f'{who}.jpgs'
        self.file=self.path.open('wb')
        self.offsets=[0]

    def add(self,rgb):
        Image.fromarray(rgb).save(self.file,format='JPEG',quality=79)
        self.offsets.append(self.file.tell())

    def close(self):
        self.file.close()
        save(self.path.with_suffix('.idx'),self.offsets)

