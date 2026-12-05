#!/usr/bin/env python3
"""Optional: pip install ezdxf matplotlib; python inspect_chassis.py."""
from pathlib import Path
import ezdxf
from ezdxf import bbox
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Arc, Rectangle
root=Path(__file__).resolve().parent
doc=ezdxf.readfile(root/'chassis_diff_drive.dxf'); box=bbox.extents(doc.modelspace())
print('DXF units:',doc.units,'outline:',box.size)
x0,y0=box.extmin.x,box.extmin.y
fig,ax=plt.subplots(figsize=(9,10))
for e in doc.modelspace():
    if e.dxftype()=='LINE':
        ax.plot([e.dxf.start.x-x0,e.dxf.end.x-x0],[e.dxf.start.y-y0,e.dxf.end.y-y0],'k-',lw=.7)
    elif e.dxftype()=='CIRCLE':
        ax.add_patch(Circle((e.dxf.center.x-x0,e.dxf.center.y-y0),e.dxf.radius,fill=False,lw=.7))
    elif e.dxftype()=='ARC':
        ax.add_patch(Arc((e.dxf.center.x-x0,e.dxf.center.y-y0),2*e.dxf.radius,2*e.dxf.radius,theta1=e.dxf.start_angle,theta2=e.dxf.end_angle,lw=.7))
# Assumption, not dimensions explicitly present in the DXF.
for center in [-2.5,222.5]:
    ax.add_patch(Rectangle((center-12.5,75-32.5),25,65,fill=False,ec='tab:blue',ls='--',lw=1.5))
    ax.plot(center,75,'+',color='tab:blue',ms=10)
ax.plot([-20,240],[75,75],ls='--',color='tab:blue',lw=.7)
for a,b,label,color in [((0,270),(220,270),'220 mm outline','black'),((-2.5,15),(222.5,15),'225 mm estimated wheel separation','tab:blue')]:
    ax.annotate('',xy=a,xytext=b,arrowprops={'arrowstyle':'<->','color':color})
    ax.text((a[0]+b[0])/2,a[1]+3,label,ha='center',color=color,fontsize=9)
ax.annotate('',xy=(255,0),xytext=(255,250),arrowprops={'arrowstyle':'<->'})
ax.text(259,125,'250 mm outline',rotation=90,va='center')
ax.set(xlim=(-30,280),ylim=(-5,295),xlabel='Drawing X (mm)',ylabel='Drawing Y / assumed forward (mm)',title='DXF chassis: measured outline, estimated wheels\n65 mm wheel diameter; assumed tire width 25 mm')
ax.set_aspect('equal');ax.grid(alpha=.2)
fig.tight_layout();fig.savefig(root/'chassis_dimensions.png',dpi=150)
