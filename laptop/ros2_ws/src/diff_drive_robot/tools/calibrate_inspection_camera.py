#!/usr/bin/env python3
"""Calibrate from actual 640x480 snapshots of a measured checkerboard.

Example: --images 'calibration/*.jpg' --columns 9 --rows 6 --square .025
Use images in the same orientation as the camera node (currently rotation 0).
"""
import argparse,glob,json
from pathlib import Path
import cv2
import numpy as np
import yaml
p=argparse.ArgumentParser();p.add_argument('--images',required=True);p.add_argument('--columns',type=int,required=True);p.add_argument('--rows',type=int,required=True);p.add_argument('--square',type=float,required=True);p.add_argument('--output',required=True);a=p.parse_args()
assert a.square>0 and a.columns>2 and a.rows>2
obj=np.zeros((a.rows*a.columns,3),np.float32);obj[:,:2]=np.mgrid[0:a.columns,0:a.rows].T.reshape(-1,2)*a.square
objects=[];pixels=[]
for filename in glob.glob(a.images):
 image=cv2.imread(filename)
 if image is None or image.shape[:2]!=(480,640):continue
 gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY);ok,corners=cv2.findChessboardCornersSB(gray,(a.columns,a.rows))
 if ok:objects.append(obj.copy());pixels.append(corners)
if len(objects)<12:raise SystemExit(f'Need >=12 usable varied board views, got {len(objects)}')
rms,k,d,r,t=cv2.calibrateCamera(objects,pixels,(640,480),None,None)
if not np.isfinite(rms) or rms>1.5:raise SystemExit(f'Reprojection RMS {rms:.3f}px too high; recapture varied sharp views')
out={'image_width':640,'image_height':480,'camera_name':'inspection_camera','distortion_model':'plumb_bob','camera_matrix':{'rows':3,'cols':3,'data':k.flatten().tolist()},'distortion_coefficients':{'rows':1,'cols':5,'data':d.flatten().tolist()},'rectification_matrix':{'rows':3,'cols':3,'data':np.eye(3).flatten().tolist()},'projection_matrix':{'rows':3,'cols':4,'data':np.column_stack((k,np.zeros(3))).flatten().tolist()},'calibration_rms_px':float(rms),'views':len(objects),'image_rotation':0}
Path(a.output).write_text(yaml.safe_dump(out));print(json.dumps({'rms_px':rms,'views':len(objects),'output':a.output}))
