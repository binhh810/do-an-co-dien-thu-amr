#!/usr/bin/env python3
"""Replay the real box insertion/removal scans; never opens ROS or motor topics.

Build a local reference from empty-scene rays only. This checks clustering and
laser orientation without relying on an unverified AMCL pose or camera intrinsics.
"""
import argparse,json,math,sys
from pathlib import Path
from types import SimpleNamespace as S
sys.path.insert(0,str(Path(__file__).parents[1]/'diff_drive_bringup/scripts'))
from inspection_core import Grid,new_clusters
p=argparse.ArgumentParser();p.add_argument('--observations',required=True);a=p.parse_args();root=Path(a.observations)
empty=json.loads((root/'removed_scans.json').read_text())
box=json.loads((root/'retry_scans.json').read_text())
info=S(width=240,height=240,resolution=.05,origin=S(position=S(x=-6.,y=-6.),orientation=S(x=0.,y=0.,z=0.,w=1.)))
grid=Grid(S(info=info,data=[-1]*(240*240)))
def put(x,y,value):
 i,j=grid.cell(x,y)
 if 0<=i<240 and 0<=j<240:
  key=j*240+i
  if value==100 or grid.data[key]!=100:grid.data[key]=value

def point(scan,index,distance):
 angle=scan['angle_min']+index*scan['angle_increment']
 return (-.05-distance*math.cos(angle),-distance*math.sin(angle),.09602668)
# Integrate only empty-scene rays; no box samples contaminate the reference.
for scan in empty[::5]:
 for i,distance in enumerate(scan['ranges']):
  if distance is None or not .12<=distance<=8:continue
  for step in range(int(distance/.025)):
   x,y,_=point(scan,i,step*.025);put(x,y,0)
  x,y,_=point(scan,i,distance);put(x,y,100)
observed=[]
for scan in box[::5]:
 points=[point(scan,i,d) if d is not None and .12<=d<=1.5 else None for i,d in enumerate(scan['ranges'])]
 groups=new_clusters(points,grid)
 front=[g for g in groups if .4<sum(p[0] for p in g)/len(g)<.7 and abs(sum(p[1] for p in g)/len(g))<.2]
 observed.append(front)
assert observed and sum(len(groups)==1 for groups in observed)>=len(observed)*.8, 'box must be one coherent new front cluster in >=80% of scans'
centers=[(sum(p[0] for p in g)/len(g),sum(p[1] for p in g)/len(g)) for groups in observed for g in groups]
result={'scans':len(observed),'single_front_cluster_scans':sum(len(groups)==1 for groups in observed),'mean_base_xy':[sum(c[i] for c in centers)/len(centers) for i in range(2)]}
print('PASS real empty/box lidar replay: '+json.dumps(result))
