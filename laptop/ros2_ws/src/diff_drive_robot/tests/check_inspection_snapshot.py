#!/usr/bin/env python3
"""Mission must retain original geometry while scan IDs change during approach."""
import sys
from pathlib import Path
from types import SimpleNamespace as S
sys.path.insert(0,str(Path(__file__).parents[1]/'diff_drive_bringup/scripts'))
from inspection_manager import Inspector
from inspection_core import Track
points=[(1.,y,.13) for y in [-.03,0.,.03]]
original=Track('fixed',(1.,0.,.13),points,0.,3.)
mission=S();Inspector.freeze_target(mission,original)
original.center=(1.5,0.,.13);original.points=[]
assert mission.target.center==(1.,0.,.13) and len(mission.target.points)==3
near=Track('different-id',(1.1,0.,.13),[(1.1,y,.13) for y in [-.03,0.,.03]],0.,3.)
mission.arrival_tracker=S(candidates=lambda now:[near]);assert Inspector.arrival_matches(mission,3.)==[near]
mission.arrival_tracker=S(candidates=lambda now:[near,near]);assert len(Inspector.arrival_matches(mission,3.))==2
far=Track('far',(1.5,0.,.13),[(1.5,y,.13) for y in [-.03,0.,.03]],0.,3.)
mission.arrival_tracker=S(candidates=lambda now:[far]);assert not Inspector.arrival_matches(mission,3.)
print('PASS immutable snapshot, new ID revalidation, ambiguity preserved, distant object rejected')

# Slow AMCL refinement is distinct from a single discontinuity. Test at the
# robot position, with cumulative drift still bounded independently.
import math
base=S(translation=S(x=0.,y=0.))
mission=S(localization_origin=(0.,0.,0.), tf=S(lookup_transform=lambda *args:S(transform=base)))
mission.localization_samples=[(i*.1,(i*.002,0.,0.)) for i in range(31)]
assert not Inspector.localization_jump(mission), '6cm gradual refinement must not be a 5cm jump'
mission.localization_samples=[(0.,(0.,0.,0.)),(.1,(.06,0.,0.))]
assert Inspector.localization_jump(mission), 'single 6cm correction must stop'
mission.localization_samples=[(i*.1,(i*.004,0.,0.)) for i in range(31)]
assert Inspector.localization_jump(mission), '12cm cumulative drift must stop'
mission.localization_samples=[(0.,(0.,0.,0.)),(.1,(0.,0.,.03))]
base.translation.x=3.
assert Inspector.localization_jump(mission), 'small yaw with large applied displacement must stop'
print('PASS correction increments, cumulative drift bound and robot-position yaw effect')

# Separate mode snapshots an actual nearest lidar point, not the centroid.
original=Track('nearest',(1.,0.,.13),[(.8,.1,.13),(1.2,-.1,.13)],0.,3.)
original.scan_origin=(0.,0.,.13);original.scan_stamp={'sec':12,'nanosec':34}
mission=S(separate_labels=True);Inspector.freeze_target(mission,original)
original.points.clear();original.center=(4.,4.,.13)
assert mission.target.center==(.8,.1,.13)
assert mission.position_stamp=={'sec':12,'nanosec':34}
print('PASS frozen nearest lidar surface point and acquisition stamp')
