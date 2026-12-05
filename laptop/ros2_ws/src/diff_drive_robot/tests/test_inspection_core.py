import math
import sys
from pathlib import Path
from types import SimpleNamespace as S
sys.path.insert(0,str(Path(__file__).parents[1]/'diff_drive_bringup/scripts'))
from inspection_core import Grid,Tracker,new_clusters,approach_goals,associate

def grid(yaw=0.):
 info=S(width=100,height=100,resolution=.05,origin=S(position=S(x=-2.5,y=-2.5),orientation=S(x=0.,y=0.,z=math.sin(yaw/2),w=math.cos(yaw/2))))
 return Grid(S(info=info,data=[0]*10000))

def test_old_map_unknown_and_walls_are_not_new():
 g=grid(); points=[(1.,y,.13) for y in [-.05,0,.05]]
 assert len(new_clusters(points,g))==1
 i,j=g.cell(1.,0.);g.data[j*100+i]=100
 assert not new_clusters(points,g)
 g=grid();i,j=g.cell(1.,0.);g.data[j*100+i]=-1
 assert not new_clusters([None,(1.,0.,.13),None],g)

def test_moving_and_missing_obstacles_never_become_static():
 tracker=Tracker();pts=[(1.,y,.13) for y in [-.05,0,.05]]
 for i in range(30):tracker.update([[(x+i*.03,y,z) for x,y,z in pts]],i*.1)
 assert not tracker.candidates(3.)
 tracker=Tracker()
 for i in range(25):tracker.update([pts],i*.1)
 assert len(tracker.candidates(2.5))==1
 assert not tracker.candidates(3.5)
 tracker.tracks[0].done=True
 assert not tracker.candidates(2.5)

def test_approach_is_free_and_facing_obstacle():
 g=grid();goals=approach_goals((1.,0.,.13),(0.,0.),g,g)
 assert goals and math.isclose(goals[0][0],.3)
 assert math.isclose(goals[0][2],0.,abs_tol=1e-9)
 g.data=[100]*10000
 assert not approach_goals((1.,0.,.13),(0.,0.),g,g)

def test_unique_projection_required():
 camera=S(k=[500.,0.,320.,0.,500.,240.,0.,0.,1.],d=[0.]*5,width=640,height=480)
 points=[(-.02,0.,1.),(0.,0.,1.),(.02,0.,1.)]
 box={'label':'box','confidence':.9,'bbox_xyxy':[300,200,340,280]}
 match,status=associate(points,camera,[box]);assert match['label']=='box' and status=='labeled'
 assert associate(points,camera,[box,dict(box,label='helmet')])[1]=='ambiguous'
 assert associate(points,camera,[])[1]=='unknown'
 assert associate([(0,0,-1)]*3,camera,[box])[1]=='target_not_visible'

def test_rotated_grid_and_unknown_clearance():
 g=grid(math.pi/2);assert g.value(-3.,-2.)==0
 assert not g.clear(10.,10.,.24)
 assert not g.clear(-2.5,-2.5,.24)


def test_laserscan_seam_is_one_obstacle():
 g=grid()
 points=[(1.,y,.13) for y in [0.,.02,.04,.06]]+[None]*5+[(1.,y,.13) for y in [-.06,-.04,-.02,0.]]
 points[0]=None
 groups=new_clusters(points,g)
 assert len(groups)==1 and len(groups[0])==7


def test_low_confidence_and_bad_boxes_are_unknown():
 camera=S(k=[500.,0.,320.,0.,500.,240.,0.,0.,1.],d=[0.]*5,width=640,height=480)
 points=[(-.02,0.,1.),(0.,0.,1.),(.02,0.,1.)]
 detections=[{'label':'box','confidence':.4,'bbox_xyxy':[300,200,340,280]},
             {'label':'box','confidence':.9,'bbox_xyxy':[float('nan'),200,340,280]},
             {'label':'box','confidence':.9,'bbox_xyxy':[]}]
 assert associate(points,camera,detections)[1]=='unknown'


def test_approach_never_falls_back_behind_obstacle():
 class OnlyBehindFree:
  def clear(self,x,y,radius): return x > 1.5
 assert not approach_goals((1.,0.,.13),(0.,0.),OnlyBehindFree(),OnlyBehindFree())
 # Same robot/target geometry as the real trial, for any accepted candidate.
 center=(.7375,-.7932,.13);robot=(-.17,-1.57);g=grid()
 for goal in approach_goals(center,robot,g,g):
  toward=(robot[0]-center[0],robot[1]-center[1])
  offset=(goal[0]-center[0],goal[1]-center[1])
  assert sum(a*b for a,b in zip(toward,offset)) > 0


def test_costmap_inflation_is_not_a_second_physical_obstacle():
 g=grid();g.data=[70]*10000
 assert not g.clear(0.,0.,.24)
 assert g.costmap_clear(0.,0.,.24)
 i,j=g.cell(0.,0.);g.data[j*100+i]=99
 assert not g.costmap_clear(0.,0.,.24)
 g.data[j*100+i]=33;i,j=g.cell(.15,0.)
 g.data[j*100+i]=99
 assert g.costmap_clear(0.,0.,.24)
 for blocked in (100,-1):
  g.data[j*100+i]=blocked
  assert not g.costmap_clear(0.,0.,.24)
 assert not g.costmap_clear(-2.45,0.,.24)


def test_goal_image_classification_is_independent_of_lidar():
 from inspection_core import goal_image_label
 box={'label':'box','confidence':.8,'bbox_xyxy':[200,100,400,350]}
 assert goal_image_label([box],[640,480])==(box,'labeled')
 assert goal_image_label([box,dict(box,label='helmet')],[640,480])[1]=='ambiguous'
 assert goal_image_label([dict(box,confidence=.49)],[640,480])[1]=='unknown'
 assert goal_image_label([dict(box,bbox_xyxy=[0,0,100,100])],[640,480])[1]=='unknown'
 assert goal_image_label([{},dict(box,bbox_xyxy=[0,0,float('nan'),480])],[640,480])[1]=='unknown'
