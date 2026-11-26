"""Pure, canvas-independent geometry primitives for the whiteboard."""
from dataclasses import dataclass
from math import hypot
from math import acos, degrees

EPSILON = 1e-9

@dataclass(frozen=True)
class Point:
    x: float
    y: float

def distance(a, b): return hypot(b.x-a.x, b.y-a.y)
def midpoint(a, b): return Point((a.x+b.x)/2, (a.y+b.y)/2)
def line_intersection(a,b,c,d):
    den=(a.x-b.x)*(c.y-d.y)-(a.y-b.y)*(c.x-d.x)
    if abs(den)<EPSILON:return None
    x=((a.x*b.y-a.y*b.x)*(c.x-d.x)-(a.x-b.x)*(c.x*d.y-c.y*d.x))/den
    y=((a.x*b.y-a.y*b.x)*(c.x-d.y)-(a.y-b.y)*(c.x*d.y-c.y*d.x))/den
    return Point(x,y)
def perpendicular_through(a,b,p,length=1000):
    dx,dy=b.x-a.x,b.y-a.y; size=hypot(dx,dy)
    if size<EPSILON:return None
    dx,dy=-dy/size,dx/size
    return Point(p.x-dx*length,p.y-dy*length),Point(p.x+dx*length,p.y+dy*length)
def parallel_through(a,b,p,length=1000):
    dx,dy=b.x-a.x,b.y-a.y; size=hypot(dx,dy)
    if size<EPSILON:return None
    dx,dy=dx/size,dy/size
    return Point(p.x-dx*length,p.y-dy*length),Point(p.x+dx*length,p.y+dy*length)
def angle_degrees(a, vertex, b):
    """Smaller angle ABC; undefined zero-length rays return None."""
    ux,uy=a.x-vertex.x,a.y-vertex.y; vx,vy=b.x-vertex.x,b.y-vertex.y
    length=hypot(ux,uy)*hypot(vx,vy)
    if length<EPSILON:return None
    return degrees(acos(max(-1.0,min(1.0,(ux*vx+uy*vy)/length))))
