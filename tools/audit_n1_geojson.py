#!/usr/bin/env python3
import argparse, hashlib, json, math, os, re, sys
from collections import defaultdict
import ijson

EARTH=6371008.8
PLACES=["কাঁচপুর","দাউদকান্দি","কুমিল্লা","ফেনী","মিরসরাই","সীতাকুণ্ড","চট্টগ্রাম"]

def xy(p): return (math.radians(p[0])*EARTH*math.cos(math.radians(23.2)), math.radians(p[1])*EARTH)
def dist(a,b):
 x1,y1=xy(a); x2,y2=xy(b); return math.hypot(x2-x1,y2-y1)
def segdist(p,a,b):
 px,py=xy(p); ax,ay=xy(a); bx,by=xy(b); dx,dy=bx-ax,by-ay
 if dx*dx+dy*dy==0:return math.hypot(px-ax,py-ay)
 t=max(0,min(1,((px-ax)*dx+(py-ay)*dy)/(dx*dx+dy*dy)))
 return math.hypot(px-(ax+t*dx),py-(ay+t*dy))
def line_len(c): return sum(dist(a,b) for a,b in zip(c,c[1:]))
def near(c,p,limit=500): return min((segdist(p,a,b) for a,b in zip(c,c[1:])),default=1e99)<=limit
def is_n1(t):
 ref=(str(t.get('ref',''))+' '+str(t.get('name',''))).upper()
 return bool(re.search(r'(^|[^A-Z0-9])N[- ]?1([^A-Z0-9]|$)',ref)) and bool(t.get('highway'))
def coords(f):
 g=f.get('geometry') or {}; c=g.get('coordinates')
 if g.get('type')=='LineString': return [[float(p[0]),float(p[1])] for p in c]
 if g.get('type')=='MultiLineString': return [[float(p[0]),float(p[1])] for line in c for p in line]
 return []
def representative_point(g):
 c=g.get('coordinates') if g else None
 if not c:return None
 if g.get('type')=='Point':
  if c and isinstance(c[0],list): c=c[0]
  return [float(c[0]),float(c[1])]
 if g.get('type')=='LineString' and c:
  p=c[len(c)//2]; return [float(p[0]),float(p[1])]
 if g.get('type')=='MultiLineString' and c and c[0]:
  p=c[0][len(c[0])//2]; return [float(p[0]),float(p[1])]
 return None
def bbox(c):
 return min(p[0] for p in c),min(p[1] for p in c),max(p[0] for p in c),max(p[1] for p in c)
def cells_for(bb,cell=.01,pad=.006):
 w,s,e,n=bb; ix0=math.floor((w-pad)/cell); ix1=math.floor((e+pad)/cell); iy0=math.floor((s-pad)/cell); iy1=math.floor((n+pad)/cell)
 return [(ix,iy) for ix in range(ix0,ix1+1) for iy in range(iy0,iy1+1)]
def md5(p):
 h=hashlib.md5();
 with open(p,'rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()

def main():
 ap=argparse.ArgumentParser(); ap.add_argument('dir'); ap.add_argument('out'); ap.add_argument('--min-lat',type=float,default=22.35); args=ap.parse_args(); os.makedirs(args.out,exist_ok=True)
 roads=os.path.join(args.dir,'roads.geojson')
 n1=[]
 with open(roads,'rb') as f:
  for x in ijson.items(f,'features.item'):
   t=x.get('properties',{}); c=coords(x)
   if len(c)>=2 and is_n1(t) and min(p[1] for p in c)>=args.min_lat: n1.append({'id':x.get('id'),'c':c,'t':t,'bb':bbox(c)})
 total=sum(line_len(s['c']) for s in n1)
 # endpoint graph / connected components with 20m tolerance
 parent=list(range(len(n1)*2))
 def find(a):
  while parent[a]!=a: parent[a]=parent[parent[a]]; a=parent[a]
  return a
 def union(a,b):
  a,b=find(a),find(b)
  if a!=b: parent[b]=a
 for i,a in enumerate(n1):
  for j,b in enumerate(n1[:i]):
   if min(dist(a['c'][0],b['c'][0]),dist(a['c'][0],b['c'][-1]),dist(a['c'][-1],b['c'][0]),dist(a['c'][-1],b['c'][-1]))<=20:
    union(2*i,2*j); union(2*i+1,2*j+1)
 comps=len({find(i) for i in range(len(parent))}) if parent else 0
 # Spatial grid of N1 segments for fast 500m candidate lookup.
 grid=defaultdict(list); cell=.01
 for i,s in enumerate(n1):
  for k in cells_for(s['bb'],cell): grid[k].append(i)
 def near_n1(c):
  if not c:return False
  cand=set()
  for k in cells_for(bbox(c),cell): cand.update(grid.get(k,()))
  return any(near(n1[i]['c'],p) for i in cand for p in (c[0],c[len(c)//2],c[-1]))
 def point_near(p):
  cand=set()
  for k in cells_for((p[0],p[1],p[0],p[1]),cell):cand.update(grid.get(k,()))
  return min((segdist(p,a,b) for i in cand for a,b in zip(n1[i]['c'],n1[i]['c'][1:])),default=1e99)
 # place candidates
 places=[]
 with open(os.path.join(args.dir,'places.geojson'),'rb') as f:
  for x in ijson.items(f,'features.item'):
   p=representative_point(x.get('geometry') or {}); t=x.get('properties',{})
   if not p:continue
   name=' '.join(str(t.get(k,'')) for k in ('name','name:bn','name:en','alt_name','official_name'))
   if any(q.lower() in name.lower() for q in PLACES):places.append((p,t))
 place_out=[]
 for q in PLACES:
  hits=[(point_near(p),p,t) for p,t in places if q.lower() in ' '.join(str(t.get(k,'')) for k in ('name','name:bn','name:en','alt_name','official_name')).lower()]
  h=min(hits,key=lambda z:z[0]) if hits else None
  place_out.append({'query':q,'found':bool(h),'lat':h[1][1] if h else None,'lon':h[1][0] if h else None,'name':h[2].get('name') if h else None,'distance_to_n1_m':round(h[0],1) if h else None,'near_n1_500m':bool(h and h[0]<=500)})
 counts=defaultdict(int)
 for filename,kind in [('buildings.geojson','buildings'),('waterways.geojson','water'),('natural.geojson','water'),('structures.geojson','bridges')]:
  path=os.path.join(args.dir,filename)
  with open(path,'rb') as f:
   for x in ijson.items(f,'features.item'):
    t=x.get('properties',{}); c=coords(x)
    if kind=='bridges' and not (t.get('bridge') not in (None,'no') or t.get('man_made') in ('bridge','bridge:structure')):continue
    if kind=='water' and not (t.get('waterway') or t.get('natural') in ('water','wetland') or t.get('landuse') in ('reservoir','basin')):continue
    if c and near_n1(c):counts[kind]+=1
 # Note: linear N1 ways can be split into mapped pieces; components reveal disconnected mapped endpoints.
 report={'source':'OpenStreetMap GeoJSON extraction','n1_way_count':len(n1),'length_km_sum_of_mapped_way_segments':round(total/1000,3),'connected_endpoint_components_20m':comps,'note':'Length is the sum of mapped N1 way geometries and may include both carriageways; component count is a mapped-geometry gap indicator, not a surveyed road-gap proof.','places':place_out,'within_500m_counts':dict(counts),'pbf_md5':md5(os.path.join(os.path.dirname(args.dir),'osm','bangladesh-latest.osm.pbf'))}
 json.dump(report,open(os.path.join(args.out,'n1_audit.json'),'w',encoding='utf8'),ensure_ascii=False,indent=2)
 json.dump({'source':'OpenStreetMap','ref':'N1','segments':[{'osm_way_id':s['id'],'name':s['t'].get('name',''),'ref':s['t'].get('ref',''),'coordinates':s['c']} for s in n1]},open(os.path.join(args.out,'n1_route.json'),'w',encoding='utf8'),ensure_ascii=False,separators=(',',':'))
 print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
