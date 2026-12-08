"""Cloud movement shared by screen and world renderers, independent of albums.

Positions, not an opacity envelope, perform the entrance and exit. Screen
coordinates describe composition; the Blender adapter projects world poses
onto actual elevated Earth coordinates and uses terrain depth occlusion.
"""
from dataclasses import dataclass
import math
from .cloud_passage import smooth


def mix(a, b, t):
    return a + (b-a)*t


@dataclass(frozen=True)
class ScreenCloudPose:
    index: int
    x: float
    y: float
    width: float
    height: float
    angle: float
    opacity: float
    blur: float
    depth: str


@dataclass(frozen=True)
class WorldCloudPose:
    index: int
    x: float
    y: float
    altitude: float
    scale: float
    evolution: float
    active: bool


@dataclass(frozen=True)
class CloudChoreography:
    """Two authored motions: bank formation and a slower, asymmetric opening.

    ``start`` follows arrival. ``exit_at`` is an optional host departure cue;
    without one, the native low clouds continue to drift indefinitely.
    """
    start: float
    kind: str = 'gather'
    exit_at: float | None = None
    seed: int = 2026
    world_delay: float = .72

    def __post_init__(self):
        if self.kind not in ('gather', 'part'):
            raise ValueError('Cloud motion must be gather or part')
        if self.start < 0 or self.world_delay <= 0:
            raise ValueError('Cloud motion needs a nonnegative start and 2D lead')
        if self.exit_at is not None and self.exit_at < self.start+3.1:
            raise ValueError('Departure must leave time for formation and reveal')

    @property
    def reveal_at(self):
        return self.start + (2.25 if self.kind == 'gather' else 2.05)

    @property
    def world_start(self):
        return self.start+self.world_delay

    def phase(self, time):
        t=time-self.start
        if t<0:return 'before'
        if self.exit_at is not None and time>=self.exit_at:return 'departure'
        if t<self.world_delay:return 'screen_entry'
        if t<1.55:return 'world_formation'
        if t<3.1:return 'parting'
        return 'hold'

    def screen(self, time):
        t=time-self.start
        if t<0:return ()
        # Each bank has its own depth, silhouette, arrival and vertical arc.
        banks=(
            (-1,.30,.99,.70,.00,.80,'far'),
            ( 1,.65,.94,.64,.13,.79,'far'),
            (-1,.64,.91,.70,.20,.98,'middle'),
            ( 1,.34,.90,.74,.34,.96,'middle'),
            (-1,.02,.82,.62,.38,.94,'near'),
            ( 1,.96,.86,.62,.48,.97,'near'),
        )
        result=[]
        for i,(side,y,width,height,lag,alpha,depth) in enumerate(banks):
            duration=.94 if self.kind=='gather' else .63
            inward=smooth((t-lag)/duration)
            opening_at=(1.12 if self.kind=='gather' else .73)+lag*.45
            opening=smooth((t-opening_at)/(1.68 if self.kind=='gather' else 2.0))
            outside=-.68 if side<0 else 1.68
            center=(.22 if side<0 else .78)+(i%3-1)*.025
            x=mix(outside,center,inward)
            x=mix(x,outside+side*.14,opening)
            # A curved departure, not the entrance sequence played backwards.
            arc=(.15 if i%2==0 else -.13)*math.sin(opening*math.pi)
            yy=y+arc+(.014 if side<0 else -.014)*math.sin(inward*math.pi)
            scale=mix(.78,1.04,inward)*(1+.14*opening if depth=='near' else 1-.06*opening)
            opacity=alpha if t>lag else 0
            if t>3.35:opacity=0  # all banks already lie outside the frame
            if opacity:
                result.append(ScreenCloudPose(i,x,yy,width*scale,height*scale,
                    side*(4*math.sin(inward*math.pi)+7*math.sin(opening*math.pi)),
                    opacity,2.2 if depth=='far' else .75 if depth=='near' else 0,depth))
        if self.exit_at is not None:
            q=(time-self.exit_at)/1.35
            if 0<q<1:
                # A wind-driven foreground tail sweeps across and leaves the
                # opposite edge. It does not replay the bilateral entrance.
                for i,y in enumerate((.10,.83)):
                    p=smooth((q-i*.10)/.84)
                    result.append(ScreenCloudPose(4+i,mix(-.8,1.85,p),y-.08*math.sin(p*math.pi),
                        .95,.51,-5+11*p,.80,1.3,'near'))
        return tuple(result)

    def world(self, time):
        t=time-self.world_start
        if t<0:return tuple(WorldCloudPose(i,0,0,.2,0,0,False) for i in range(4))
        # Distinct final positions leave the landmark and photograph legible.
        rests=((.24,.28,.23),(.53,.19,.31),(.16,.52,.17),(.41,.65,.21))
        result=[]
        for i,(rx,ry,rh) in enumerate(rests):
            side=-1 if i%2==0 else 1
            lag=i*.09
            born=smooth((t-lag)/.68)
            if self.kind=='gather':
                approach=smooth((t-lag)/1.12)
                sx=-.16 if side<0 else 1.13
                sy=ry+(.14 if i%2==0 else -.15)
                cx=.36+side*.075;cy=ry+(.04 if i<2 else -.04)
                x=mix(sx,cx,approach);y=mix(sy,cy,approach)
                split=smooth((t-1.05-i*.07)/1.0)
                x=mix(x,rx,split);y=mix(y,ry,split)
            else:
                # Several billows form one bank, then open at different depths.
                split=smooth((t-lag)/1.9)
                x=mix(.365+side*.025,rx,split)
                y=mix(.40+(i-1.5)*.035,ry,split)
            drift=max(0,t-2.2)
            x+=.014*math.sin(drift*.52+i)*smooth(drift/.7)
            y+=.009*math.sin(drift*.38+i*1.7)*smooth(drift/.7)
            altitude=mix(rh+.13,rh,born)
            scale=mix(.40,1,born)
            evolution=self.seed*.001+i*.51+t*.10+.24*math.sin(born*math.pi)
            active=t>lag
            if self.exit_at is not None:
                out=smooth((time-self.exit_at-i*.07)/1.25)
                x+=out*1.35;y-=out*(.08+.025*i);altitude+=out*.10
                active=active and time<self.exit_at+1.7
            result.append(WorldCloudPose(i,x,y,altitude,scale,evolution,active))
        return tuple(result)
