#!/usr/bin/env python3
"""Image-level smoke test for checkerboard detection/calibration, no ROS/camera."""
import math,subprocess,sys,tempfile
from pathlib import Path
import cv2,numpy as np,yaml
root=Path(__file__).parents[1]
k=np.array([[700.,0.,320.],[0.,710.,240.],[0.,0.,1.]])
texture=np.full((700,1000,3),255,np.uint8)
for y in range(7):
 for x in range(10):
  if (x+y)%2==0:texture[y*100:(y+1)*100,x*100:(x+1)*100]=0
outer=np.array([[-.025,-.025,0.],[.225,-.025,0.],[.225,.15,0.],[-.025,.15,0.]],np.float64)
source=np.array([[0,0],[1000,0],[1000,700],[0,700]],np.float32)
with tempfile.TemporaryDirectory() as directory:
 d=Path(directory)
 for i in range(16):
  r=np.array([.25*math.sin(i*.8),.3*math.cos(i*.7),.12*math.sin(i*.5)])
  t=np.array([-.10+.025*math.sin(i),-.06+.02*math.cos(i),.65+.12*math.sin(i*.6)])
  pixels=cv2.projectPoints(outer,r,t,k,np.zeros(5))[0].reshape(-1,2).astype(np.float32)
  image=cv2.warpPerspective(texture,cv2.getPerspectiveTransform(source,pixels),(640,480),borderValue=(180,180,180))
  cv2.imwrite(str(d/f'{i:02d}.jpg'),image)
 subprocess.run([sys.executable,str(root/'tools/calibrate_inspection_camera.py'),'--images',str(d/'*.jpg'),'--columns','9','--rows','6','--square','.025','--output',str(d/'camera.yaml')],check=True)
 result=yaml.safe_load((d/'camera.yaml').read_text());estimated=np.array(result['camera_matrix']['data']).reshape(3,3)
 assert abs(estimated[0,0]/700-1)<.03 and abs(estimated[1,1]/710-1)<.03
 assert abs(estimated[0,2]-320)<10 and abs(estimated[1,2]-240)<10
 assert result['calibration_rms_px']<1.
 print('PASS rendered varied checkerboards -> corner extraction -> calibrated intrinsics within 3% of fixture truth')
