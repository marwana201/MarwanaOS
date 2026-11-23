"""Pure, canvas-independent geometry primitives for the whiteboard."""
from dataclasses import dataclass
from math import hypot, sqrt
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
def circle_circle_intersections(a,r1,b,r2):
    d=distance(a,b)
    if d<EPSILON or d>r1+r2+EPSILON or d<abs(r1-r2)-EPSILON:return ()
    x=(r1*r1-r2*r2+d*d)/(2*d); h2=max(0,r1*r1-x*x); h=sqrt(h2)
    px=a.x+x*(b.x-a.x)/d;py=a.y+x*(b.y-a.y)/d
    rx=-(b.y-a.y)*h/d;ry=(b.x-a.x)*h/d
    first=Point(px+rx,py+ry);second=Point(px-rx,py-ry)
    return (first,) if h<EPSILON else (first,second)

def angle_degrees(a, vertex, b):
    """Smaller angle ABC; undefined zero-length rays return None."""
    ux,uy=a.x-vertex.x,a.y-vertex.y; vx,vy=b.x-vertex.x,b.y-vertex.y
    length=hypot(ux,uy)*hypot(vx,vy)
    if length<EPSILON:return None
    return degrees(acos(max(-1.0,min(1.0,(ux*vx+uy*vy)/length))))

def line_circle_intersections(a,b,center,radius):
    dx,dy=b.x-a.x,b.y-a.y; fx,fy=a.x-center.x,a.y-center.y
    aa=dx*dx+dy*dy
    if aa<EPSILON:return ()
    bb=2*(fx*dx+fy*dy); cc=fx*fx+fy*fy-radius*radius
    disc=bb*bb-4*aa*cc
    if disc < -EPSILON:return ()
    if abs(disc)<=EPSILON:
        t=-bb/(2*aa);return (Point(a.x+t*dx,a.y+t*dy),)
    root=sqrt(disc);t1=(-bb-root)/(2*aa);t2=(-bb+root)/(2*aa)
    return (Point(a.x+t1*dx,a.y+t1*dy),Point(a.x+t2*dx,a.y+t2*dy))
