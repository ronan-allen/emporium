#!/usr/bin/env python3
import concurrent.futures as futures
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from urllib.parse import urlsplit

G = 1024**3
colour = sys.stdout.isatty() and 'NO_COLOR' not in os.environ and os.getenv('TERM') != 'dumb'
node = socket.gethostname().split('.')[0]
base = '/nodes/' + node
created = None
distros = ['Debian', 'Ubuntu', 'Alpine Linux', 'Other / custom']
roots = ['https://cloud.debian.org/images/cloud/',
         'https://cloud-images.ubuntu.com/releases/',
         'https://dl-cdn.alpinelinux.org/alpine/']

import curses as c
import textwrap
from collections import deque

class Back(Exception): pass

class Screen:
    steps = ['Distribution','Cloud image','Compute','Storage','Network','Guest setup','Review','Deploy']
    def __init__(self,win):
        self.w = win
        self.memo = {}
        self.history = []
        self.compute = None
        self.cache = {}
        self.msg = ''
        self.logs = deque(maxlen=100)
        self.result = 'No changes made.'
        self.step = 0
        self.heading = 'Node inventory'
        self.colors = [0,c.A_BOLD,c.A_REVERSE,c.A_DIM,c.A_BOLD,c.A_REVERSE,c.A_BOLD]
        if c.has_colors() and colour:
            c.start_color()
            try: c.use_default_colors(); bg=-1
            except c.error: bg=c.COLOR_BLACK
            for i,(fg,b) in enumerate([(6,bg),(0,6),(6,bg),(3,bg),(7,4),(2,bg)],1):
                c.init_pair(i,fg,b)
                self.colors[i]=c.color_pair(i)
        c.set_escdelay(70)
        self.cursor(0)

    def cursor(self,on):
        try: c.curs_set(on)
        except c.error: pass

    def put(self,y,x,s,t=0,width=None,bold=False):
        width=min(self.W-x,width if width is not None else self.W)
        if width<1 or not 0<=y<self.H: return
        s=''.join(v if v.isprintable() else ' ' for v in str(s))
        if len(s)>width: s=s[:width-1]+'…'
        try: self.w.addstr(y,x,s,self.colors[t] | (c.A_BOLD if bold else 0))
        except c.error: pass

    def box(self,y,x,h,w,t=3):
        if w<3 or h<2:return
        self.put(y,x,'╭'+'─'*(w-2)+'╮',t)
        for line in range(y+1,y+h-1):
            self.put(line,x,'│',t)
            self.put(line,x+w-1,'│',t)
        self.put(y+h-1,x,'╰'+'─'*(w-2)+'╯',t)

    def frame(self,label,footer):
        self.H,self.W=self.w.getmaxyx()
        H,W=self.H,self.W
        self.w.erase()
        self.cursor(0)
        self.wide=W>=96 and H>=23
        self.x=29 if self.wide else 4
        self.span=max(10,W-self.x-4)
        mode='DRY RUN' if '--dry-run' in sys.argv else 'CREATE'
        self.put(0,0,('  ▰▰  PROXMOX VE    /    CLOUD-INIT').ljust(W),5,bold=True)
        info=f'{node}   •   {mode}  '
        self.put(0,max(36,W-len(info)),info,5,bold=True)
        if self.wide:
            self.box(2,1,H-4,24)
            self.put(3,4,'WORKFLOW',1,bold=True)
            for i,step in enumerate(self.steps,1):
                style=2 if i==self.step else 6 if i<self.step else 0
                mark='✓ ' if i<self.step else f'{i:02}'
                self.put(i+4,2,f'  {mark}   {step}'.ljust(22),style)
            self.put(14,4,'CONFIGURATION',1,bold=True)
            for n,(k,v) in enumerate(list(self.memo.items())[-max(1,H-19):]):
                self.put(16+n,3,k,1,6)
                self.put(16+n,10,v,0,14)
        self.box(2,self.x-3,H-4,self.span+6)
        self.put(3,self.x,f'{self.step:02} / 08   {self.heading.upper()}',1,self.span,True)
        filled=self.span*self.step//8
        self.put(4,self.x,'━'*filled,1)
        self.put(4,self.x+filled,'─'*(self.span-filled),3)
        self.put(6,self.x,label,0,self.span,True)
        self.put(H-2,2,self.msg,4,W-4)
        self.put(H-1,0,('  '+footer).ljust(W),5)
        if H<18 or W<60:
            self.w.erase()
            self.put(0,0,'Resize to at least 60 × 18',4)

    def key(self):
        self.w.refresh()
        k=self.w.get_wch()
        if k in ('\x03','\x04',c.KEY_F10):raise KeyboardInterrupt
        if k=='\x1b':
            self.w.timeout(70)
            try:
                if self.w.get_wch() in ('[','O'):
                    k={'A':c.KEY_UP,'B':c.KEY_DOWN,'C':c.KEY_RIGHT,'D':c.KEY_LEFT}.get(self.w.get_wch(),k)
            except c.error:pass
            finally:self.w.timeout(-1)
            if k=='\x1b':
                if self.history:raise Back
                raise KeyboardInterrupt
        if self.H<18 or self.W<60:
            if k=='q':raise KeyboardInterrupt
            return c.KEY_RESIZE
        return k

    def prev(self,label):
        if self.index<len(self.history):
            key,val=self.history[self.index]
            if key==label:
                self.index+=1
                return val
            del self.history[self.index:]
        return None

    def save(self,label,value):
        self.msg=''
        self.history.append((label,value))
        self.index+=1
        return value

    def menu(self,label,rows,default=''):
        if not rows:raise ValueError('No options for '+label)
        old=self.prev(label)
        if old is not None and old in rows:return rows.index(old)
        if old is not None:
            self.index-=1
            del self.history[self.index:]
        pos=int(default or 1)-1
        while True:
            self.frame(label,'Arrows  Select     Enter  Choose     Esc  Back     Q  Quit')
            x,w=self.x,self.span
            detail=rows[pos].partition('\n')[2].strip()
            if not detail and label=='Distribution':
                detail=roots[pos] if pos<3 else 'Local disks and custom image URLs'
            if label=='Image' and detail:
                filename=rows[pos].split('  ',1)[-1].strip().split('  ·')[0]
                if self.H>=24:detail=filename+'   /   '+detail
            lines=textwrap.wrap(detail,w-2,break_on_hyphens=False)[:max(1,min(4,self.H-16))]
            end=self.H-4
            if lines:
                end-=len(lines)+2
                self.put(end+1,x,'SOURCE',1)
                for j,line in enumerate(lines):self.put(end+2+j,x,line,0,w)
            count=max(1,end-7)
            if label=='Distribution' and self.H>=24 and w>=58:
                for j,tag in enumerate(['DEBIAN','UBUNTU','ALPINE','CUSTOM']):
                    left=x+j*(w//4)
                    tile=w//4-1
                    top=8
                    style=1 if j==pos else 3
                    self.box(top,left,7,tile,style)
                    for line,art in enumerate([['  ╭──╮ ','  │ ╭╯ ','  ╰─   '],['  ● ●  ',' ● ◯   ','  ● ●  '],['   ▲   ','  ╱◢╲  ',' ◢███◣ '],[' ╭───╮ ',' │›_ │ ',' ╰───╯ ']][j]):
                        self.put(top+1+line,left+1,art.center(tile-2),style)
                    self.put(top+4,left+1,tag.center(tile-2),2 if j==pos else 0,bold=True)
                    self.put(top+5,left+1,(rows[j].split()[-2]+' local').center(tile-2),0)
                if end>=18:
                    self.put(16,x,['Debian  /  GenericCloud','Ubuntu Server  /  Released builds','Alpine Linux  /  NoCloud','Custom  /  Local disk or URL'][pos],1,w,True)
                    self.put(17,x,'x86_64     •     QCOW2 / raw     •     Cloud-Init',0,w)
                count=0
            first=max(0,min(pos-count//2,len(rows)-count))
            for i in range(first,min(first+count,len(rows))):
                row=rows[i].split('\n')[0]
                if label=='Image' and row.startswith('REMOTE'):
                    match=re.search(r'-(\d+(?:\.\d+)*)-',row)
                    if match:
                        release=match[1]
                        row=f'REMOTE   {self.memo["OS"]} {release}   ·   amd64   ·   '+row.rsplit(' ·  ',1)[-1]
                prefix='  ›  ' if i==pos else '     '
                self.put(8+i-first,x,(prefix+row).ljust(w),2 if i==pos else 0,w,i==pos)
            self.put(3,x+w-9,f'{pos+1:>4}/{len(rows)}',1)
            k=self.key()
            if k in ('q','Q'):raise KeyboardInterrupt
            if k in ('\r','\n',c.KEY_ENTER):
                self.save(label,rows[pos])
                return pos
            if k in (c.KEY_DOWN,c.KEY_RIGHT,'j','\t'):pos=(pos+1)%len(rows)
            if k in (c.KEY_UP,c.KEY_LEFT,'k',c.KEY_BTAB):pos=(pos-1)%len(rows)
            if k in (c.KEY_HOME,c.KEY_PPAGE):pos=max(0,pos-count) if k==c.KEY_PPAGE and count else 0
            if k in (c.KEY_END,c.KEY_NPAGE):pos=min(len(rows)-1,pos+count) if k==c.KEY_NPAGE and count else len(rows)-1
            if isinstance(k,str) and k in '123456789' and int(k)<=len(rows):pos=int(k)-1

    def compute_form(self):
        # Record the form as one step. Keep the draft even when Esc pops that step.
        old = self.prev('VM settings')
        if old is not None:
            return old
        labels = ('Cluster VM ID', 'VM name', 'CPU cores', 'Memory (MiB)', 'Disk (GiB)')
        limits = ((100, 999999999), None, (1, 256), (64, 999999999), (1, 999999))
        if self.compute is None:
            self.compute = [str(int(api('/cluster/nextid'))), 'cloud-init-vm', '4', '2048', '16']
        values = self.compute
        focus, pos, fresh = 0, len(values[0]), True
        submit = len(labels)
        while True:
            self.frame('Virtual hardware and identity', '↑↓ / Tab  Move   Enter  Next   Esc  Back   F10  Quit')
            if self.H < 18 or self.W < 60:
                self.key()
                continue
            x = self.x
            gap = 2 if self.H >= 24 else 1
            width = min(self.span - 19, 60)
            for i, label in enumerate(labels):
                y = 8 + i * gap
                active = focus == i
                self.put(y, x, ('› ' if active else '  ') + label, 1 if active else 0, 18, active)
                offset = max(0, pos - width + 1) if active else 0
                shown = values[i][offset:offset+width]
                self.put(y, x+18, shown.ljust(width), 2 if active else 5)
                if active:
                    cursor = (y, x+18+pos-offset)
            self.put(9+submit*gap, x+18, '  Continue to storage  →  ', 2 if focus==submit else 1, bold=True)
            if focus != submit:
                self.cursor(1)
                self.w.move(*cursor)
            key = self.key()
            enter = key in ('\n', '\r', c.KEY_ENTER)
            if enter and focus == submit:
                for i, (value, bounds) in enumerate(zip(values, limits)):
                    if bounds is None:
                        if len(value)>253 or not all(re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?', part)
                                                      for part in value.split('.')):
                            self.msg = 'Enter a valid VM name, for example web-01.'
                            break
                    else:
                        low, high = bounds
                        if not re.fullmatch('[0-9]{1,10}', value) or not low <= int(value) <= high:
                            self.msg = f'{labels[i]} must be between {low} and {high}.'
                            break
                        values[i] = str(int(value))
                else:
                    try:
                        api('/cluster/nextid', '--vmid', values[0])
                    except subprocess.CalledProcessError:
                        i = 0
                        self.msg = 'VM ID unavailable or validation failed. Check the ID.'
                    else:
                        return self.save('VM settings', tuple(values))
                focus, pos, fresh = i, len(values[i]), True
                continue
            if enter or key in (c.KEY_DOWN, c.KEY_UP, '\t', c.KEY_BTAB):
                delta = -1 if key in (c.KEY_UP, c.KEY_BTAB) else 1
                focus = (focus + delta) % (submit + 1)
                pos = len(values[focus]) if focus < submit else 0
                fresh = True
                self.msg = ''
                continue
            if focus == submit or key == c.KEY_RESIZE:
                continue
            value = values[focus]
            if key == c.KEY_LEFT: pos = max(0, pos-1)
            elif key == c.KEY_RIGHT: pos = min(len(value), pos+1)
            elif key == c.KEY_HOME: pos = 0
            elif key == c.KEY_END: pos = len(value)
            elif key == c.KEY_DC: value = value[:pos]+value[pos+1:]
            elif key in (c.KEY_BACKSPACE, '\x7f', '\b', '\x15'):
                if fresh or key == '\x15': value, pos = '', 0
                elif pos: value, pos = value[:pos-1]+value[pos:], pos-1
            elif isinstance(key, str) and key.isprintable():
                if fresh: value, pos = '', 0
                value = value[:pos]+key+value[pos:]
                pos += 1
            else:
                continue
            values[focus] = value
            self.msg = ''
            fresh = False

    def ask(self,label,default=''):
        old=self.prev(label)
        if old is not None:return old
        s=str(default)
        pos=len(s)
        fresh=True
        while True:
            self.frame(label,'Type to replace   Enter  Accept   Esc  Back   F10  Quit')
            x,w=self.x,self.span
            self.box(8,x,3,w,1)
            offset=max(0,pos-w+5)
            self.put(9,x+2,s[offset:],2 if fresh else 0,w-4)
            if self.H>=26:
                self.box(15,x,7,w)
                self.put(16,x+2,'VM CONFIGURATION',1)
                previous=dict(zip(('Cluster VM ID','Name','CPU cores','Memory in MiB','Disk in GiB'), self.compute or []))
                for j,key in enumerate(['Cluster VM ID','Name','CPU cores','Memory in MiB','Disk in GiB','Network']):
                    col=x+2+(j//3)*(w//2)
                    val=s if key==label else previous.get(key,self.memo.get('NIC','—') if key=='Network' else '—')
                    self.put(17+j%3,col,key,1,14)
                    self.put(17+j%3,col+15,val,0,w//2-18)
            self.put(12,x,'Default   '+str(default) if default!='' else 'Enter a value or accept a blank field.',1,w)
            if self.H>=18 and self.W>=60:
                self.cursor(1)
                self.w.move(9,x+2+pos-offset)
            k=self.key()
            if k in ('\r','\n',c.KEY_ENTER):return self.save(label,s.strip() or str(default))
            if k==c.KEY_RESIZE:continue
            if k in (c.KEY_BACKSPACE,'\x7f','\b'):
                if fresh:s='';pos=0
                elif pos:s=s[:pos-1]+s[pos:];pos-=1
            elif k==c.KEY_LEFT:pos=max(0,pos-1)
            elif k==c.KEY_RIGHT:pos=min(len(s),pos+1)
            elif k==c.KEY_HOME:pos=0
            elif k==c.KEY_END:pos=len(s)
            elif k==c.KEY_DC:s=s[:pos]+s[pos+1:]
            elif k=='\x15':s='';pos=0
            elif isinstance(k,str) and k.isprintable():
                if fresh:s='';pos=0
                s=s[:pos]+k+s[pos:];pos+=1
            fresh=False

    def status(self,s):
        self.frame(s,'Ctrl+C  Interrupt')
        for i,line in enumerate(list(self.logs)[-max(1,self.H-12):]):
            self.put(8+i,self.x,line,0,self.span)
        self.w.refresh()

    def review(self,fields,action):
        offset=0
        dry='--dry-run' in sys.argv
        while True:
            self.frame('Review configuration','↑ ↓  Scroll   Esc  Edit   Q  Cancel   '+('Enter  Finish' if dry else 'F5  Create'))
            lines=[]
            for k,v in fields:
                for j,line in enumerate(textwrap.wrap(v,self.span-16,break_on_hyphens=False)):
                    lines.append(('' if j else k,line))
            limit=max(1,self.H-13)
            offset=min(offset,max(0,len(lines)-limit))
            for i,(k,v) in enumerate(lines[offset:offset+limit]):
                self.put(8+i,self.x,k,1)
                self.put(8+i,self.x+16,v)
            self.put(self.H-5,self.x,'  DRY RUN   No changes' if dry else '  F5   Create '+action,2)
            k=self.key()
            if k in ('q','Q'):raise KeyboardInterrupt
            if k==c.KEY_DOWN:offset+=1
            if k==c.KEY_UP:offset=max(0,offset-1)
            if dry and k in ('\n','\r',c.KEY_ENTER):
                self.result='Dry run complete. No VM created.'
                return False
            if not dry and k==c.KEY_F5:return True

def title(s):
    if s[0].isdigit():
        ui.step=8 if '/' in s[:3] else int(s[:2])
        ui.heading=s if ui.step==8 else s[2:].strip()
    ui.status('Working …')

def warn(s):
    ui.msg=str(s)

def ask(label,default=''):
    return ui.ask(label,default)

def menu(label,rows,default=''):
    return ui.menu(label,rows,default)

def yes(label,default=False):
    return menu(label,['No','Yes'],2 if default else 1)==1

def output(*args):
    p=subprocess.run(args,text=True,capture_output=True)
    if p.returncode:
        raise subprocess.CalledProcessError(p.returncode,args,stderr=p.stderr)
    return p.stdout.strip()

def number(label, default, low, high):
    while True:
        s = ask(label, default)
        if re.fullmatch('[0-9]{1,10}', s) and low <= int(s) <= high:
            return int(s)
        warn(f'Enter {low} to {high}')

def api(path, *args):
    return json.loads(output('pvesh','get',path,*args,'--output-format','json'))

def run(*args):
    label=' '.join(args[:2])
    ui.status(label)
    with subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace') as p:
        for line in p.stdout:
            ui.logs.append(line.strip())
            ui.status(label)
        if p.wait():raise RuntimeError(label+' failed\n'+'\n'.join(list(ui.logs)[-6:]))

def read_index(url):
    with urllib.request.urlopen(url, timeout=6) as r:
        return r.read(8*1024*1024).decode(errors='replace')

def links(url, pattern):
    return sorted({v for v in re.findall(r"""href=["']([^"']+)["']""",read_index(url),re.I)
                   if re.fullmatch(pattern,v)})

def version(s):
    return tuple(map(int,re.findall(r'\d+',s)))

def remote(d):
    root = roots[d]
    if d == 0:
        branches = links(root, r'[a-z]+/')
        branches = [b for b in branches if b not in ('archive/','daily/','sid/','testing/','weekly/')]
    elif d == 1:
        branches = [b for b in links(root,r'\d\d\.\d\d/') if b >= '20.04/']
    else:
        branches = [b for b in links(root,r'v3\.\d+/') if version(b) >= (3,18)]
    def scan(b):
        directory = root + b + ['latest/','release/','releases/cloud/'][d]
        pattern = [r'debian-\d+-genericcloud-amd64\.qcow2',
                   r'ubuntu-\d+\.\d+-server-cloudimg-amd64\.img',
                   r'alpine-[\d.]+-x86_64-(?:bios-)?cloudinit-r\d+\.qcow2'][d]
        try:
            files = links(directory, pattern)
        except (OSError,ValueError):
            return None
        if files:
            name = max(files,key=version)
            sums = ['SHA512SUMS','SHA256SUMS',name+'.sha512'][d]
            return (name+'  ·  '+b.rstrip('/'),directory+name,directory+sums)
    with futures.ThreadPoolExecutor(6) as pool:
        return sorted(filter(None,pool.map(scan,branches)),key=lambda x:version(x[0]),reverse=True)

# Always keep the original download separate from guest customisation.
CACHE = Path(os.getenv('PVE_IMAGE_DIR') or '/var/lib/vz/import').absolute()

def cache_target(image,d):
    filename = Path(urlsplit(image[1]).path).name
    filename = re.sub(r'[^a-zA-Z0-9._-]', '_',filename).strip('._-') or 'cloud-image'
    if d<3 and ('debian','ubuntu','alpine')[d] not in filename.lower():
        filename = ('debian','ubuntu','alpine')[d]+'-'+filename
    if filename.lower().startswith(('vm-','base-')): filename='cloud-'+filename
    if not filename.lower().endswith(('.qcow2','.img','.raw')): filename+='.img'
    dest=CACHE/filename
    count=1
    while os.path.lexists(dest):
        count+=1
        dest=CACHE/f'{Path(filename).stem}-{count}{Path(filename).suffix}'
    return dest

def keep_original(path,dest):
    ui.status('Saving original image to '+str(dest))
    dest.parent.mkdir(parents=True,exist_ok=True)
    # Publish only complete files. A concurrent download must never be overwritten.
    path.chmod(0o600)
    if path.stat().st_dev==dest.parent.stat().st_dev:
        os.link(path,dest)
        path.unlink()
    else:
        with tempfile.TemporaryDirectory(dir=dest.parent,prefix='.pve-download-') as tmp:
            partial=Path(tmp)/'image'
            shutil.copyfile(path,partial)
            partial.chmod(0o600)
            os.link(partial,dest)
        path.unlink()
    ui.saved=dest
    ui.logs.append('✓ Saved '+str(dest))

def local_images(stores):
    dirs = {CACHE,Path('/var/lib/vz/images'),Path('/var/lib/vz/import'),Path.cwd()}
    dirs.update(Path('/mnt/pve').glob('*/import'))
    for st in stores:
        if st.get('active') and st.get('path'):
            for sub in ('import','images','template/iso'):
                dirs.add(Path(st['path'])/sub)
    found = {}
    for folder in sorted(dirs):
        if not folder.is_dir(): continue
        for path, subs, names in os.walk(folder):
            subs[:] = [s for s in subs if not s.isdigit() and not s.startswith('.')
                       and len(Path(path).relative_to(folder).parts)<2 and folder != Path.cwd()]
            for name in names:
                n = name.lower()
                if not n.endswith(('.qcow2','.img','.raw')) or n.startswith(('vm-','base-')): continue
                file = Path(path)/name
                if not file.is_file() or file.is_symlink(): continue
                d = next((i for i,k in enumerate(('debian','ubuntu','alpine')) if k in n),3)
                found[str(file)] = (d,(name,str(file),None))
    return list(found.values())

def choose_image(stores, offline):
    local = local_images(stores)
    cache = ui.cache
    while True:
        title('01  Distribution')
        d = menu('Distribution',[f'{s:18} {sum(k==i for k,_ in local)} local' for i,s in enumerate(distros)])
        ui.memo["OS"]=distros[d]
        items = [x for k,x in local if k==d]
        if d<3 and not offline:
            if d not in cache:
                ui.status('Discovering releases on '+urlsplit(roots[d]).hostname+' …')
                try: cache[d] = remote(d)
                except (ValueError,OSError) as e:
                    warn(e)
                    cache[d] = []
            if not cache[d]: warn('No matching remote builds found. Local and custom sources remain available.')
            items += cache[d]
        title('02  Cloud image  /  '+distros[d])
        rows = [('REMOTE' if sums else 'LOCAL ')+'  '+name+'\n        '+src for name,src,sums in items]
        i = menu('Image',rows+['Custom URL or local file','Back to distributions'])
        if i<len(items): return d,items[i]
        if i==len(items):
            src = ask('Trusted image URL or path')
            if re.match('^https?://',src):
                if src.startswith('http:') and not yes('Unencrypted HTTP. Continue'): continue
                return d,(Path(urlsplit(src).path).name,src,None)
            p = Path(src).expanduser()
            if p.is_file(): return d,(p.name,str(p.resolve()),None)
            warn('File unavailable')

def storage_list():
    return [s for s in api(base+'/storage') if s.get('active') and s.get('enabled',1)]

def storage_choice(stores,size):
    disks = sorted([s for s in stores if 'images' in s.get('content','').split(',')],
                   key=lambda s:s.get('avail',0),reverse=True)
    if not disks: raise ValueError('No active VM disk storage on '+node)
    rows = [f"{s['storage']:20} {s['type']:10} {s.get('avail',0)/G:9,.1f} GiB free  "
            +('shared' if s.get('shared') else 'local') for s in disks]
    while True:
        st = disks[menu('VM storage',rows,1 if len(rows)==1 else '')]
        if st.get('avail',0) >= size*G or yes('Less free space than requested. Allow thin provisioning'):
            break
    ci = st['storage']
    if len(rows)>1 and yes('Use separate Cloud-Init storage'):
        ci = disks[menu('Cloud-Init storage',rows)]['storage']
    return st['storage'],ci

def network():
    nets = api(base+'/network','--type','any_bridge')
    try:
        zones = {v['vnet']:v.get('zone','') for v in api('/cluster/sdn/vnets')}
    except subprocess.CalledProcessError:
        zones = {}
    nets.sort(key=lambda x:x['iface'])
    rows = []
    for n in nets:
        name = n['iface']
        kind = 'SDN / '+zones[name] if name in zones else n.get('type','bridge')
        rows.append(f"{name:15} {kind:18} MTU {n.get('mtu') or 'auto'}  {n.get('comments','') or ''}".strip())
    i = menu('Network',rows+['Manual bridge or VNet','No network adapter'])
    if i==len(rows)+1: return []
    bridge = nets[i]['iface'] if i<len(rows) else ask('Bridge or VNet ID')
    if not re.fullmatch(r'[\w.-]{1,15}',bridge,re.ASCII): raise ValueError('Invalid interface')
    nic = 'virtio,bridge='+bridge
    tag = number('Guest VLAN tag (0 for untagged, including normal SDN use)',0,0,4094)
    if tag: nic += f',tag={tag}'
    while True:
        mtu = number('MTU (1 inherits bridge, 0 uses guest default)',1,0,65535)
        if mtu in (0,1) or mtu>=576: break
        warn('Choose 0, 1 or an MTU of at least 576')
    if mtu: nic += f',mtu={mtu}'
    if yes('Enable Proxmox NIC firewall'): nic += ',firewall=1'
    args = ['--net0',nic]
    mode = menu('Cloud-Init IPv4',['DHCP','Static IPv4','Leave unset'],1)
    if mode==0: args += ['--ipconfig0','ip=dhcp']
    if mode==1:
        while True:
            try:
                addr = ask('Address/prefix')
                if '/' not in addr: raise ValueError('Include the prefix length')
                cfg = 'ip='+str(ipaddress.IPv4Interface(addr))
                gw = ask('Gateway (blank for none)')
                if gw: cfg += ',gw='+str(ipaddress.IPv4Address(gw))
                args += ['--ipconfig0',cfg]
                break
            except ValueError as e: warn(e)
    return args

def stage(image,target):
    name,src,sums = image
    expected = None
    if sums:
        manifest = read_index(sums)
        algo = 'sha256' if sums.endswith('SHA256SUMS') else 'sha512'
        digest = hashlib.new(algo)
        for line in manifest.splitlines():
            parts = line.split()
            if parts and (sums.endswith('.sha512') or
                          (len(parts)>1 and parts[-1].lstrip('*./')==src.split('/')[-1])):
                expected = parts[0].lower()
                break
        if not expected or not re.fullmatch('[a-f0-9]{'+str(2*digest.digest_size)+'}',expected):
            raise ValueError('Missing checksum at '+sums)
    online = src.startswith(('http://','https://'))
    start = time.monotonic()
    last = done = 0
    with (urllib.request.urlopen(src,timeout=60) if online else open(src,'rb')) as stream:
        total = int(stream.headers.get('Content-Length') or 0) if online else os.fstat(stream.fileno()).st_size
        if total > shutil.disk_usage(target.parent).free: raise ValueError('Insufficient staging space. Set TMPDIR.')
        with target.open('wb') as out:
            while True:
                data = stream.read(1024**2)
                if data:
                    if expected: digest.update(data)
                    out.write(data)
                    done += len(data)
                now = time.monotonic()
                if not data or (now-last>0.4 and done!=total):
                    pct = min(1,done/total) if total else 0
                    bar = ('█'*int(22*pct)).ljust(22,'░')
                    stat = f'{bar} {pct:4.0%}' if total else 'Transferring'
                    ui.status(f'{stat}  {done/2**20:.1f} MiB  {done/2**20/max(.01,now-start):.1f} MiB/s')
                    last = now
                if not data: break
    if not done or total and total!=done: raise ValueError('Incomplete image')
    if expected:
        if expected!=digest.hexdigest(): raise ValueError('Checksum mismatch')
        ui.logs.append('✓ '+algo.upper()+' verified')

def inspect_disk(path):
    info = json.loads(output('qemu-img','info','--output=json',str(path)))
    if info['format'] not in ('raw','qcow2') or info.get('backing-filename') or info.get('encrypted'):
        raise ValueError('Use a standalone, unencrypted QCOW2 or raw image')
    if info.get('format-specific',{}).get('data',{}).get('data-file'):
        raise ValueError('External data file unsupported')
    return info

def wizard():
    global created
    ui.status('Loading node storage and local images …')
    stores = storage_list()
    paths = {s['storage']:s.get('path') for s in api('/storage')}
    for s in stores:
        s['path'] = paths.get(s['storage']) or s.get('path')
        if not s['path'] and s['type'] in ('nfs','cifs','cephfs','glusterfs'):
            s['path'] = '/mnt/pve/'+s['storage']
    d,image = choose_image(stores,'--offline' in sys.argv)
    ui.memo["Image"]=image[0].split(" ·")[0]
    keep=None
    if image[1].startswith(('https://','http://')):
        dest=cache_target(image,d)
        if menu('Remote image',['Use once','Keep a local copy and use it\n'+str(dest)],1)==1:
            keep=dest
    title('03  Virtual machine')
    vmid, name, cores, ram, disk_size = ui.compute_form()
    size = int(disk_size)
    ui.memo.update(ID=vmid,Name=name)
    ui.memo["Size"]=f"{cores}c / {ram}M"
    title('04  Storage')
    disk,ci = storage_choice(stores,size)
    ui.memo["Disk"]=disk
    title('05  Network')
    net = network()
    ui.memo["NIC"]=net[1].split("bridge=")[1].split(",")[0] if net else "None"
    title('06  Guest setup')
    opts = []
    user = ask('Cloud-Init username (blank for image default)')
    if user: opts += ['--ciuser',user]
    key = ask('SSH public key file (blank to skip)')
    if key:
        key = str(Path(key).expanduser().resolve(strict=True))
        if not Path(key).is_file(): raise ValueError('Invalid public key path')
        opts += ['--sshkeys',key]
    else: warn('No key supplied. Configure access before first boot.')
    agent = menu('QEMU guest agent',['Enable channel only','Leave disabled']+
                 (['Install on staged copy and enable'] if shutil.which('virt-customize') else []),1)
    if agent!=1: opts += ['--agent','enabled=1']
    template = yes('Convert to template')
    action = 'template' if template else 'stopped VM'
    title('07  Review  /  '+action)
    fields = [('Image',image[1]),('Node',node),('VM',vmid+'  '+name),
                ('Resources',f'{cores} cores  ·  {ram} MiB  ·  {size} GiB'),
                ('Storage',disk+'  ·  Cloud-Init '+ci),('Network',' '.join(net) or 'none'),
                ('Guest',' '.join(opts) or 'defaults'),('Agent install','yes' if agent==2 else 'no'),
                ('Staging',tempfile.gettempdir())]
    if keep:fields.insert(1,('Keep copy',str(keep)))
    if not image[2]:warn('Local/custom image. No automatic checksum verification.')
    if not ui.review(fields,action):return
    ui.history.clear()
    ui.msg=''
    with tempfile.TemporaryDirectory(prefix='pve-cloud-') as tmp:
        title('1/4  Stage image')
        path = Path(tmp)/'disk.img'
        if ',' in str(path): raise ValueError('Use a TMPDIR without commas')
        stage(image,path)
        info = inspect_disk(path)
        if keep:
            keep_original(path,keep)
            if agent==2 or ',' in str(keep):
                ui.status('Preparing a private VM copy …')
                shutil.copyfile(keep,path)
            else:
                path=keep
        if info['virtual-size']>size*G:
            raise ValueError(f"Source requires at least {(info['virtual-size']+G-1)//G} GiB. Shrinking refused.")
        if agent==2:
            run('virt-customize','--format',info['format'],'-a',str(path),'--install','qemu-guest-agent')
        title('2/4  Create VM '+vmid)
        api('/cluster/nextid','--vmid',vmid)
        run('qm','create',vmid,'--name',name,'--cores',cores,'--memory',ram,
            '--machine','q35','--ostype','l26','--scsihw','virtio-scsi-pci',
            '--serial0','socket','--vga','serial0',*net,*opts)
        created = vmid
        title('3/4  Import disk  /  '+disk)
        run('qm','set',vmid,'--scsi0',f'{disk}:0,import-from={path}')
        if info['virtual-size'] < size*G:
            run('qm','resize',vmid,'scsi0',f'{size}G')
        title('4/4  Configure Cloud-Init')
        run('qm','set',vmid,'--ide2',ci+':cloudinit','--boot','order=scsi0')
        if template: run('qm','template',vmid)
        created = None
        ui.result=f'Created {action} {vmid} on {node}.'
        if keep:ui.result+='\nSaved image: '+str(keep)

def session(win):
    global ui
    ui=Screen(win)
    while True:
        ui.index=0
        ui.memo.clear()
        ui.step=0
        ui.msg=''
        try:
            wizard()
            return ui.result
        except Back:
            if ui.history:ui.history.pop()

def interrupt(*_):
    raise KeyboardInterrupt

if __name__=='__main__':
    signal.signal(signal.SIGTERM,interrupt)
    try:
        if '--help' in sys.argv:
            print('python3 cloud-init.py [--dry-run] [--offline]  |  Esc back, F10 quit, F5 deploy')
            print('Remote images can be kept in',CACHE,'(override with PVE_IMAGE_DIR).')
            sys.exit(0)
        if set(sys.argv[1:])-{'--offline','--dry-run'}:raise ValueError('Unknown flag. See --help')
        if os.geteuid():raise ValueError('Run as root on a Proxmox node')
        if not sys.stdin.isatty() or not sys.stdout.isatty():raise ValueError('Interactive terminal required')
        for cmd in ('qm','pvesh','qemu-img'):
            if not shutil.which(cmd):raise ValueError('Missing '+cmd)
        print(c.wrapper(session))
    except (KeyboardInterrupt,EOFError,Exception) as e:
        print(getattr(e,'stderr',None) or str(e) or 'Cancelled')
        if getattr(globals().get('ui'),'saved',None): print('Saved image:',ui.saved)
        if created: print(f'Partial VM retained. Inspect with qm config {created}')
        sys.exit(130 if isinstance(e,KeyboardInterrupt) else 1)
