#!/usr/bin/env python3
import argparse, hashlib, json, math, os, sys
import re
from collections import defaultdict
import osmium

PLACES = ["কাঁচপুর", "দাউদকান্দি", "কুমিল্লা", "ফেনী", "মিরসরাই", "সীতাকুণ্ড", "চট্টগ্রাম"]
PLACE_EN = {"কanchpur": "কাঁচপুর", "kanchpur": "কাঁচপুর", "daudkandi": "দাউদকান্দি", "comilla": "কুমিল্লা", "cumilla": "কুমিল্লা", "feni": "ফেনী", "mirsarai": "মিরসরাই", "sitakunda": "সীতাকুণ্ড", "chittagong": "চট্টগ্রাম", "chattogram": "চট্টগ্রাম"}
EARTH = 6371008.8

def xy(lon, lat, lat0=23.2):
    return (math.radians(lon) * EARTH * math.cos(math.radians(lat0)), math.radians(lat) * EARTH)

def hav(a,b):
    x1,y1=xy(*a); x2,y2=xy(*b); return math.hypot(x2-x1,y2-y1)

def pseg(p,a,b):
    px,py=xy(*p); ax,ay=xy(*a); bx,by=xy(*b); dx,dy=bx-ax,by-ay
    if dx*dx+dy*dy == 0: return math.hypot(px-ax,py-ay)
    t=max(0,min(1,((px-ax)*dx+(py-ay)*dy)/(dx*dx+dy*dy)))
    return math.hypot(px-(ax+t*dx),py-(ay+t*dy))

def line_len(c): return sum(hav(a,b) for a,b in zip(c,c[1:]))
def near_line(coords,p,limit=500): return min((pseg(p,a,b) for a,b in zip(coords,coords[1:])), default=1e99) <= limit

def tags_dict(tags): return {k:v for k,v in tags}

class Audit(osmium.SimpleHandler):
    def __init__(self):
        super().__init__(); self.n1=[]; self.places=[]; self.features=[]
    def way(self,w):
        t=tags_dict(w.tags); c=[]
        for n in w.nodes:
            if n.location.valid(): c.append([n.lon,n.lat])
        if len(c)<2: return
        ref=(t.get('ref','')+' '+t.get('name','')).upper()
        if re.search(r'(^|[^A-Z0-9])N[- ]?1([^A-Z0-9]|$)', ref) and t.get('highway'):
            self.n1.append({'id':w.id,'c':c,'t':t})
        # Save candidate nearby features only after N1 geometry is known in pass 2.
    def node(self,n):
        t=tags_dict(n.tags)
        name=' '.join(t.get(k,'') for k in ('name','name:bn','name:en','alt_name','official_name')).lower()
        if any(x.lower() in name for x in PLACES) or any(x in name for x in PLACE_EN):
            self.places.append({'id':n.id,'p':[n.lon,n.lat],'t':t})

class FeaturePass(osmium.SimpleHandler):
    def __init__(self,n1):
        super().__init__(); self.n1=n1; self.count=defaultdict(int); self.ids=defaultdict(list)
        self.cell=0.005; self.grid=defaultdict(list)
        for s in n1:
            c=s['c']; west=min(p[0] for p in c)-0.006; east=max(p[0] for p in c)+0.006
            south=min(p[1] for p in c)-0.006; north=max(p[1] for p in c)+0.006
            for ix in range(math.floor(west/self.cell), math.floor(east/self.cell)+1):
                for iy in range(math.floor(south/self.cell), math.floor(north/self.cell)+1): self.grid[(ix,iy)].append(s)
    def near(self,p):
        ix,iy=math.floor(p[0]/self.cell),math.floor(p[1]/self.cell)
        return any(near_line(s['c'],p,500) for dx in (-1,0,1) for dy in (-1,0,1) for s in self.grid.get((ix+dx,iy+dy),()))
    def way(self,w):
        t=tags_dict(w.tags); c=[]
        for n in w.nodes:
            if n.location.valid(): c.append([n.lon,n.lat])
        if len(c)<2: return
        if not any(self.near(p) for p in (c[0], c[len(c)//2], c[-1])): return
        if 'building' in t: self.count['buildings']+=1; self.ids['buildings'].append(w.id)
        if t.get('waterway') or t.get('natural') in ('water','wetland') or t.get('landuse') in ('reservoir','basin'): self.count['water']+=1; self.ids['water'].append(w.id)
        if t.get('bridge') not in (None,'no') or t.get('man_made') in ('bridge','bridge:structure'): self.count['bridges']+=1; self.ids['bridges'].append(w.id)
    def node(self,n):
        t=tags_dict(n.tags)
        if (t.get('natural') in ('water','wetland') or t.get('waterway')) and n.location.valid():
            p=[n.lon,n.lat]
            if self.near(p): self.count['water']+=1; self.ids['water'].append(n.id)

def components(segs):
    # endpoint-connected components at 20 m tolerance; this identifies missing gaps.
    pts=[]
    for i,s in enumerate(segs): pts += [(i,0,s['c'][0]),(i,1,s['c'][-1])]
    parent=list(range(len(pts)))
    def find(x):
        while parent[x]!=x: parent[x]=parent[parent[x]]; x=parent[x]
        return x
    def union(a,b):
        a,b=find(a),find(b)
        if a!=b: parent[b]=a
    for i,(si,ei,pi) in enumerate(pts):
        for j in range(i):
            sj,ej,pj=pts[j]
            if si!=sj and hav(pi,pj)<=20: union(i,j)
    groups=defaultdict(list)
    for i,p in enumerate(pts): groups[find(i)].append(p)
    return groups

def md5(path):
    h=hashlib.md5()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('pbf'); ap.add_argument('out'); args=ap.parse_args(); os.makedirs(args.out,exist_ok=True)
    a=Audit(); a.apply_file(args.pbf,locations=True,idx='flex_mem')
    # Deduplicate exact OSM way ids and calculate length.
    segs=list({x['id']:x for x in a.n1}.values())
    total=sum(line_len(s['c']) for s in segs)
    groups=components(segs)
    largest=max(groups.values(),key=len) if groups else []
    # nearest place to any N1 segment and distance.
    place_out=[]
    for q in PLACES:
        cand=[]
        for p in a.places:
            txt=' '.join(p['t'].get(k,'') for k in ('name','name:bn','name:en','alt_name','official_name'))
            if q.lower() in txt.lower() or any(alias in txt.lower() for alias in [q.lower()]): cand.append(p)
        best=None
        for p in cand:
            d=min((pseg(p['p'],s['c'][i],s['c'][i+1]) for s in segs for i in range(len(s['c'])-1)),default=1e99)
            if best is None or d<best[0]: best=(d,p)
        place_out.append({'query':q,'found':best is not None,'lat':best[1]['p'][1] if best else None,'lon':best[1]['p'][0] if best else None,'name':best[1]['t'].get('name') if best else None,'distance_to_n1_m':round(best[0],1) if best else None,'near_n1_500m':bool(best and best[0]<=500)})
    fp=FeaturePass(segs); fp.apply_file(args.pbf,locations=True,idx='flex_mem')
    route={'source':'OpenStreetMap','highway_ref':'N1','length_km_sum_of_mapped_way_segments':round(total/1000,3),'way_count':len(segs),'connected_endpoint_components':len(groups),'largest_component_endpoint_count':len(largest),'note':'Length is the sum of mapped N1 way geometries; divided carriageways can make this larger than the single centerline route distance.','places':place_out,'within_500m_counts':dict(fp.count),'md5':md5(args.pbf),'gap_method':'Endpoint components use 20m snapping; component count indicates disconnected mapped pieces, not a proof of a physical road gap.'}
    json.dump(route,open(os.path.join(args.out,'n1_audit.json'),'w',encoding='utf8'),ensure_ascii=False,indent=2)
    # compact route geometry for Godot integration
    compact={'source':'OpenStreetMap','ref':'N1','segments':[{'osm_way_id':s['id'],'name':s['t'].get('name',''),'ref':s['t'].get('ref',''),'coordinates':s['c']} for s in segs]}
    json.dump(compact,open(os.path.join(args.out,'n1_route.json'),'w',encoding='utf8'),ensure_ascii=False,separators=(',',':'))
    print(json.dumps(route,ensure_ascii=False,indent=2))
if __name__=='__main__': main()
