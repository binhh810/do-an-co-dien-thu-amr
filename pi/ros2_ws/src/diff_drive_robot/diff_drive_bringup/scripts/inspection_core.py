"""Geometry and temporal evidence for new-obstacle inspection, independent of ROS."""
import math
from dataclasses import dataclass


def transform_point(p, t):
    q = t.rotation
    x, y, z, w = q.x, q.y, q.z, q.w
    vx, vy, vz = p
    tx, ty, tz = 2*(y*vz-z*vy), 2*(z*vx-x*vz), 2*(x*vy-y*vx)
    return (vx+w*tx+y*tz-z*ty+t.translation.x,
            vy+w*ty+z*tx-x*tz+t.translation.y,
            vz+w*tz+x*ty-y*tx+t.translation.z)


class Grid:
    def __init__(self, msg):
        self.info, self.data = msg.info, msg.data
        q = msg.info.origin.orientation
        self.yaw = math.atan2(2*(q.w*q.z+q.x*q.y), 1-2*(q.y*q.y+q.z*q.z))

    def cell(self, x, y):
        dx, dy = x-self.info.origin.position.x, y-self.info.origin.position.y
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        return math.floor((c*dx+s*dy)/self.info.resolution), math.floor((-s*dx+c*dy)/self.info.resolution)

    def value(self, x, y):
        i, j = self.cell(x, y)
        if not (0 <= i < self.info.width and 0 <= j < self.info.height):
            return -1
        return self.data[j*self.info.width+i]

    def occupied_near(self, x, y, distance=.16):
        i, j = self.cell(x, y)
        r = math.ceil(distance/self.info.resolution)
        return any(self.data[b*self.info.width+a] >= 65
                   for a in range(max(0, i-r), min(self.info.width, i+r+1))
                   for b in range(max(0, j-r), min(self.info.height, j+r+1)))

    def clear(self, x, y, radius, maximum=60):
        # Check the entire disk, including unknown/out-of-map cells.
        step = self.info.resolution/2
        count = math.ceil(radius/step)
        return all(0 <= self.value(x+i*step, y+j*step) <= maximum
                   for i in range(-count, count+1) for j in range(-count, count+1)
                   if (i*step)**2+(j*step)**2 <= radius**2)

    def costmap_clear(self, x, y, radius):
        # Nav2 OccupancyGrid: 1..98 inflation, 99 inscribed, 100 lethal,
        # -1 unknown. Inflation already accounts for the robot's radius.
        # Still check the full clearance disk for actual lethal/unknown cells.
        return 0 <= self.value(x, y) <= 98 and self.clear(x, y, radius, maximum=99)


def new_clusters(points, baseline, jump=.14, min_points=3, max_width=1.2):
    groups, group = [], []
    for point in list(points)+[None]:
        new = (point is not None and baseline.value(*point[:2]) == 0
               and not baseline.occupied_near(*point[:2]))
        if not new or (group and math.dist(point, group[-1]) > jump):
            if len(group) >= min_points and max(math.dist(a, group[0]) for a in group) <= max_width:
                groups.append(group)
            group = []
        if new:
            group.append(point)
    # A forward object can straddle LaserScan -pi/+pi. Merge the two edge
    # groups so the same obstacle does not become two inspection targets.
    if (len(groups) > 1 and math.dist(groups[-1][-1], groups[0][0]) <= jump):
        merged = groups[-1]+groups[0]
        if max(math.dist(a, merged[0]) for a in merged) <= max_width:
            groups = [merged]+groups[1:-1]
    return groups


@dataclass
class Track:
    key: str
    center: tuple
    points: list
    first: float
    last: float
    count: int = 1
    anchor: tuple = ()
    done: bool = False
    cooldown: float = 0.


class Tracker:
    def __init__(self, prefix='new'):
        self.prefix = prefix
        self.tracks = []
        self.serial = 0

    def update(self, groups, now):
        used = set()
        for points in groups:
            center = tuple(sum(p[i] for p in points)/len(points) for i in range(3))
            match = next((t for t in sorted(self.tracks, key=lambda t: math.dist(t.center, center))
                          if t.key not in used and math.dist(t.center, center) < .20), None)
            if match is None:
                self.serial += 1
                match = Track(f'{self.prefix}-{self.serial:04d}', center, points, now, now, anchor=center)
                self.tracks.append(match)
            else:
                if now-match.last > .7 or math.dist(match.anchor, center) > .10:
                    match.first, match.count, match.anchor = now, 0, center
                match.center, match.points, match.last = center, points, now
                match.count += 1
            used.add(match.key)
        self.tracks = [t for t in self.tracks if t.done or now-t.last < 5]

    def candidates(self, now, include_cooldown=False):
        return [t for t in self.tracks if not t.done and (include_cooldown or now >= t.cooldown)
                and now-t.last < .6 and now-t.first >= 2. and t.count >= 8]


def approach_goals(center, robot, baseline, local, standoff=.7, radius=.24):
    start = math.atan2(robot[1]-center[1], robot[0]-center[0])
    # Approach the visible surface from the robot side (within 46 degrees).
    # Never fall back behind the object: its unseen geometry is unknown.
    angles = [0, .4, -.4, .8, -.8]
    goals = []
    for offset in angles:
        angle = start+offset
        x, y = center[0]+standoff*math.cos(angle), center[1]+standoff*math.sin(angle)
        if baseline.clear(x, y, radius) and local.clear(x, y, radius):
            goals.append((x, y, math.atan2(center[1]-y, center[0]-x)))
    return sorted(goals, key=lambda g: math.dist(g[:2], robot[:2]))


def associate(points_optical, camera, detections, minimum_confidence=.5):
    """Require a unique box covering >=60% of projected positive-depth lidar hits."""
    k, d = camera.k, list(camera.d)+[0.]*5
    pixels = []
    for x, y, z in points_optical:
        if z <= .05:
            continue
        x, y = x/z, y/z
        r2 = x*x+y*y
        radial = 1+d[0]*r2+d[1]*r2*r2+d[4]*r2*r2*r2
        xd = x*radial+2*d[2]*x*y+d[3]*(r2+2*x*x)
        yd = y*radial+d[2]*(r2+2*y*y)+2*d[3]*x*y
        u, v = k[0]*xd+k[2], k[4]*yd+k[5]
        if 0 <= u < camera.width and 0 <= v < camera.height:
            pixels.append((u, v))
    if len(pixels) < 3:
        return None, 'target_not_visible'
    matches = []
    for detection in detections:
        try:
            x1, y1, x2, y2 = detection['bbox_xyxy']
            confidence = float(detection['confidence'])
            if (not all(math.isfinite(v) for v in (x1,y1,x2,y2,confidence))
                    or x2 <= x1 or y2 <= y1 or not minimum_confidence <= confidence <= 1
                    or not isinstance(detection.get('label'), str)):
                continue
        except (KeyError, ValueError, TypeError):
            continue
        coverage = sum(x1 <= u <= x2 and y1 <= v <= y2 for u, v in pixels)/len(pixels)
        if coverage >= .6:
            matches.append(dict(detection, lidar_coverage=coverage))
    if len(matches) != 1:
        return None, 'ambiguous' if matches else 'unknown'
    return matches[0], 'labeled'


def goal_image_label(detections, image_size, minimum_confidence=.5):
    """Classify the goal-facing image, without projecting or consulting lidar."""
    try:
        width,height=image_size
        if not all(isinstance(v,(int,float)) and math.isfinite(v) and v > 0 for v in (width,height)):
            return None,'invalid_image_size'
    except (TypeError,ValueError):return None,'invalid_image_size'
    if not isinstance(detections,list):return None,'unknown'
    candidates=[]
    for detection in detections:
        try:
            x1,y1,x2,y2=detection['bbox_xyxy'];confidence=float(detection['confidence'])
            if (all(math.isfinite(v) for v in (x1,y1,x2,y2,confidence))
                    and minimum_confidence <= confidence <= 1.
                    and isinstance(detection['label'],str) and detection['label']
                    and 0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height
                    and x1 <= width/2 <= x2 and y1 <= height/2 <= y2):
                candidates.append(dict(detection))
        except (KeyError,TypeError,ValueError):continue
    return (candidates[0],'labeled') if len(candidates)==1 else (None,'ambiguous' if candidates else 'unknown')
