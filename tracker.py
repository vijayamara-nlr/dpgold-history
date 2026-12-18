import csv, datetime as dt, html, json, os, pathlib, queue, re, threading, tkinter as tk, urllib.request, webbrowser
from tkinter import ttk
BASE = pathlib.Path(os.environ.get('LOCALAPPDATA',str(pathlib.Path.home()))) / 'DPGoldTracker'
BASE.mkdir(parents=True,exist_ok=True)
LOCAL=BASE/'rates.csv'
CONFIG=pathlib.Path(__file__).with_name('settings.json')
URLS=['https://statewisebcast.dpgold.in:7768/VOTSBroadcastStreaming/Services/xml/GetLiveRateByTemplateID/dpgold','https://www.dpgold.com/']

def extract(text):
    text=re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]*>',' ',text)))
    m=re.search(r'GOLD\s+(?:IMPORTED|IMP)\s*999\b',text,re.I)
    if not m: raise ValueError('GOLD IMPORTED 999 not found in source')
    fragment=text[m.end():m.end()+160]
    nums=re.findall(r'(?<![\w.])(?:\d{1,3}(?:,\d{3})+|\d{4,7})(?:\.\d+)?',fragment)
    for n in nums:
        val=float(n.replace(',',''))
        if 1000<=val<=1000000: return val
    raise ValueError('Price could not be parsed')

def fetch():
    errors=[]
    for url in URLS:
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Cache-Control':'no-cache'})
            with urllib.request.urlopen(req,timeout=8) as r: raw=r.read(500000).decode('utf-8','replace')
            return extract(raw),url
        except Exception as e: errors.append(str(e))
    raise RuntimeError(' / '.join(errors)[:200])

class Tracker:
 def __init__(self,root):
    self.root=root;root.title('DP Gold Imported 999 - 24h');root.geometry('900x610');root.configure(bg='#101827')
    self.events=queue.Queue();self.points=[];self.busy=False;self.cloudbusy=False
    self.sec=tk.IntVar(value=5);self.auto=tk.BooleanVar(value=True)
    self.price=tk.StringVar(value='No rate yet');self.status=tk.StringVar(value='Ready');self.history_status=tk.StringVar(value='Cloud history not configured')
    self.cloud=tk.StringVar(value='')
    try:self.cloud.set(json.loads(CONFIG.read_text()).get('history_csv_url',''))
    except Exception: pass
    head=tk.Frame(root,bg='#101827');head.pack(fill='x',padx=16,pady=12)
    tk.Label(head,text='GOLD IMPORTED 999',bg='#101827',fg='#f2c45a',font=('Segoe UI',21,'bold')).pack(anchor='w')
    tk.Label(head,textvariable=self.price,bg='#101827',fg='white',font=('Segoe UI',25,'bold')).pack(anchor='w')
    tk.Label(head,textvariable=self.status,bg='#101827',fg='#a9c2d8',wraplength=850,justify='left').pack(anchor='w')
    bar=tk.Frame(root,bg='#101827');bar.pack(fill='x',padx=16)
    tk.Checkbutton(bar,text='Auto-refresh',variable=self.auto,bg='#101827',fg='white',selectcolor='#101827',activebackground='#101827').pack(side='left')
    tk.Label(bar,text='Every',bg='#101827',fg='white').pack(side='left')
    ttk.Combobox(bar,textvariable=self.sec,values=[1,3,5],width=3,state='readonly').pack(side='left',padx=5)
    tk.Label(bar,text='seconds',bg='#101827',fg='white').pack(side='left')
    tk.Button(bar,text='Refresh now',command=self.refresh).pack(side='left',padx=9)
    tk.Button(bar,text='Open DP Gold',command=lambda:webbrowser.open(URLS[1])).pack(side='left')
    self.canvas=tk.Canvas(root,bg='#19283d',highlightthickness=0);self.canvas.pack(fill='both',expand=True,padx=16,pady=10)
    self.canvas.bind('<Configure>',lambda e:self.draw())
    tk.Label(root,textvariable=self.history_status,bg='#101827',fg='#a9c2d8',wraplength=855,justify='left').pack(anchor='w',padx=16)
    footer=tk.Frame(root,bg='#101827');footer.pack(fill='x',padx=16,pady=15)
    tk.Label(footer,text='Always-on history CSV HTTPS URL:',bg='#101827',fg='white').pack(side='left')
    tk.Entry(footer,textvariable=self.cloud,width=48).pack(side='left',padx=7)
    tk.Button(footer,text='Save / Reload',command=self.save_cloud).pack(side='left')
    self.read_local();self.root.after(100,self.refresh);self.root.after(100,self.load_cloud);self.root.after(300,self.drain);self.root.after(1000,self.tick);self.root.after(60000,self.cloud_tick)
 def read_local(self):
    if LOCAL.exists():
        try:
            with LOCAL.open(newline='',encoding='utf-8') as f:
                for row in csv.DictReader(f):
                    try:self.points.append((dt.datetime.fromisoformat(row['timestamp']),float(row['rate'])))
                    except (ValueError,KeyError):pass
        except OSError:pass
    self.draw()
 def refresh(self):
    if self.busy:return
    self.busy=True;self.status.set('Checking live DP Gold...')
    def work():
        try:self.events.put(('live',fetch()))
        except Exception as ex:self.events.put(('error',str(ex)))
    threading.Thread(target=work,daemon=True).start()
 def tick(self):
    if self.auto.get():self.refresh()
    try:n=int(self.sec.get())
    except (ValueError,tk.TclError):n=5
    self.root.after(max(1,min(n,5))*1000,self.tick)
 def cloud_tick(self):
    self.load_cloud();self.root.after(60000,self.cloud_tick)
 def save_cloud(self):
    url=self.cloud.get().strip()
    if url and not url.startswith('https://'):
        self.history_status.set('History URL must be HTTPS');return
    CONFIG.write_text(json.dumps({'history_csv_url':url}),encoding='utf-8');self.load_cloud()
 def load_cloud(self):
    url=self.cloud.get().strip()
    if not url or self.cloudbusy:return
    self.cloudbusy=True
    def work():
        try:
            request=urllib.request.Request(url,headers={'User-Agent':'DPGoldTracker/1.2'})
            with urllib.request.urlopen(request,timeout=12) as response:data=response.read(2000000).decode('utf-8-sig')
            rows=[]
            for row in csv.DictReader(data.splitlines()):
                try:
                    t=dt.datetime.fromisoformat(row['timestamp'].replace('Z','+00:00'))
                    if t.tzinfo:t=t.astimezone().replace(tzinfo=None)
                    v=float(row['rate'])
                    if 1000<=v<=1000000:rows.append((t,v))
                except (KeyError,ValueError):pass
            self.events.put(('cloud',rows))
        except Exception as ex:self.events.put(('cloud_error',str(ex)))
    threading.Thread(target=work,daemon=True).start()
 def drain(self):
    try:
        while True:
            kind,value=self.events.get_nowait()
            if kind=='live':
                self.busy=False;rate,url=value;stamp=dt.datetime.now()
                self.points.append((stamp,rate))
                with LOCAL.open('a',newline='',encoding='utf-8') as f:
                    writer=csv.writer(f)
                    if f.tell()==0:writer.writerow(['timestamp','rate'])
                    writer.writerow([stamp.isoformat(),rate])
                self.price.set(f'₹{rate:,.2f}');self.status.set(f'Last fetched: {stamp:%H:%M:%S} | {url}');self.draw()
            elif kind=='error':self.busy=False;self.status.set('Live source unavailable: '+value)
            elif kind=='cloud':
                self.cloudbusy=False;before=len(self.points)
                keys={(t.isoformat(),r) for t,r in self.points}
                for t,v in value:
                    if (t.isoformat(),v) not in keys:self.points.append((t,v));keys.add((t.isoformat(),v))
                self.points.sort(); self.history_status.set(f'Cloud readings loaded: {len(value)}. New unique readings: {len(self.points)-before}.');self.draw()
            elif kind=='cloud_error':self.cloudbusy=False;self.history_status.set('Cloud history unavailable: '+value[:160])
    except queue.Empty:pass
    self.root.after(300,self.drain)
 def draw(self):
    c=self.canvas;c.delete('all');w=max(380,c.winfo_width());h=max(210,c.winfo_height());l=92;r=w-25;t=25;b=h-40
    now=dt.datetime.now();start=now-dt.timedelta(hours=24)
    items=sorted((tm,v) for tm,v in self.points if start<=tm<=now)
    for i in range(5):
        y=t+(b-t)*i/4;c.create_line(l,y,r,y,fill='#39516c',dash=(3,5))
        x=l+(r-l)*i/4;c.create_text(x,b+17,text=f'-{24-i*6}h' if i<4 else 'Now',fill='#baccdd')
    if not items:c.create_text(w/2,h/2,text='No actual rates recorded during the last 24 hours',fill='white');return
    lo=min(v for _,v in items);hi=max(v for _,v in items);pad=max((hi-lo)*0.12,2);lo-=pad;hi+=pad
    for i in range(5):c.create_text(l-8,t+(b-t)*i/4,text=f'{hi-(hi-lo)*i/4:,.0f}',anchor='e',fill='#baccdd')
    xy=[]
    for tm,val in items:
        xy.extend([l+(tm-start).total_seconds()/86400*(r-l),b-(val-lo)/(hi-lo)*(b-t)])
    if len(xy)>=4:c.create_line(*xy,fill='#ffcd60',width=2)
    c.create_oval(xy[-2]-4,xy[-1]-4,xy[-2]+4,xy[-1]+4,fill='#ffcd60',outline='')
    if items:self.price.set(f'₹{items[-1][1]:,.2f}')
if __name__=='__main__': Tracker(tk.Tk()).root.mainloop()
