"""Seek-safe 2D atmosphere, composed around independent content layers.

Cloud veils use declared, pre-rendered RGBA texture assets. Persistent world
clouds are supplied by the native Blender adapter, never substituted here.
"""
from dataclasses import replace
from functools import lru_cache
import math
import random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from terra_cantata.weather.composition import RendererBindings


class ScreenWeatherRenderer:
    def __init__(self, registry, size, *, cloud_frames=()):
        self.size=tuple(size);self.cloud_frames=tuple(cloud_frames);self.plan=None
        self.bindings=RendererBindings(('screen.rgba',))
        for kind,handler in [('screen.sunbeams',self.sunbeams),('screen.cloud_veil',self.cloud_veil),('screen.cloud_shadow',self.cloud_shadow),('screen.air_haze',self.air_haze),('screen.rain_streaks',self.precipitation),('screen.snow_flakes',self.precipitation)]:
            self.bindings.bind(registry.get(kind),handler)
        self.small=(640,360);y,x=np.mgrid[0:360,0:640];self.x=x.astype(np.float32)/640;self.y=y.astype(np.float32)/360
        self.layers={};self.current=[]

    def render(self,frame,plan, *, protected_regions=()):
        # Optional host masks, in normalized screen coordinates. A standalone
        # weather scene has no implicit photograph or reserved content area.
        self.protected_regions=tuple(protected_regions)
        if any(not 0<=x0<x1<=1 or not 0<=y0<y1<=1 for x0,y0,x1,y1 in self.protected_regions):
            raise ValueError('Protected regions must be normalized rectangles')
        self.plan=plan;self.layers={key:Image.new('RGBA',self.size) for key in ('behind_content','in_front_of_content')};self.current=[]
        screen=replace(frame,effects=tuple(e for e in frame.effects if e.space=='screen_2d'))
        self.bindings.dispatch(screen)
        return self.layers

    def add(self,sample,layer):
        if sample.strength<=0:return
        self.layers[sample.layer].alpha_composite(layer)
        self.current.append({'instance':sample.instance_id,'role':sample.role,'layer':sample.layer,'strength':sample.strength})

    def tint(self,mask,color):
        alpha=Image.fromarray(np.uint8(np.clip(mask,0,1)*255),'L').resize(self.size,Image.Resampling.BILINEAR)
        layer=Image.new('RGBA',self.size,tuple(color)+(0,));layer.putalpha(alpha);return layer

    def sunbeams(self,sample):
        if sample.strength<=0:return
        # A fan of three soft, widening shafts. The source is off-screen, in the
        # upper left, consistent with the shot's key light. Slowly moving gaps
        # retain shape at hold, rather than fading into a brightness wash.
        t=sample.time_seconds;spread=dict(sample.parameters)['spread'];x,y=self.x,self.y
        mask=np.zeros(self.small[::-1],np.float32)
        for i,(center,width,weight) in enumerate(((.03,.022,1),(.22,.033,.85),(.39,.018,.55))):
            slope=.22+spread*.25
            axis=center+y*slope+.008*math.sin(t*.22+i*2.1)
            sigma=width*(.55+y*1.4)
            shaft=np.exp(-((x-axis)/sigma)**2)
            mask+=shaft*weight
        envelope=(1-np.clip((self.y-.78)/.26,0,1))*(.65+.35*self.y)
        mask*=envelope*sample.strength*.64
        self.add(sample,self.tint(mask,(255,243,205)))

    @lru_cache(maxsize=12)
    def cloud_image(self,index):
        paths=self.cloud_frames[index];image=Image.new('RGBA',self.size)
        for path in paths:
            with Image.open(path) as src:image.alpha_composite(src.convert('RGBA').resize(self.size,Image.Resampling.BILINEAR))
        return image

    def cloud_veil(self,sample):
        if sample.strength<=0:return
        if not self.cloud_frames:raise ValueError('screen.cloud_veil requires a declared RGBA cloud texture sequence')
        pulse=next((p for p in self.plan.pulses if p.component.instance_id==sample.instance_id),None)
        if pulse is None:raise ValueError('Cloud veil must declare its transition interval')
        p=max(0,min(1,(sample.time_seconds-float(self.plan.start+pulse.begin))/float(pulse.end-pulse.begin)))
        opening=dict(sample.parameters)['direction']<0
        q=.13+p*.87 if opening else p
        index=min(len(self.cloud_frames)-1,round(q*(len(self.cloud_frames)-1)))
        layer=self.cloud_image(index).copy()
        # Strength includes the host's entry/exit mask; the actual texture itself
        # contains the spatial motion and far/near bank depth.
        strength=min(1,sample.strength*1.3)
        layer.putalpha(layer.getchannel('A').point([round(v*strength) for v in range(256)]))
        self.add(sample,layer)

    def cloud_shadow(self,sample):
        if sample.strength<=0:return
        t=sample.time_seconds;direction=dict(sample.parameters).get('direction',1)
        x,y=self.x,self.y
        wave=(np.sin(x*6+y*4-direction*t*.5)+np.sin(x*11-y*5-direction*t*.31)*.4+1.4)/2.8
        mask=np.clip(wave,0,1)**1.8*sample.strength*.54
        self.add(sample,self.tint(mask,(37,52,63)))

    def air_haze(self,sample):
        if sample.strength<=0:return
        warm=dict(sample.parameters)['warmth'];t=sample.time_seconds
        color=(round(230+warm*15),round(237+warm*3),round(240-warm*20))
        # Slow lateral ribbons preserve the terrain silhouette in the centre.
        x,y=self.x,self.y
        ribbon=.35+.30*np.sin(x*4+y*5+t*.14)**2+.2*(1-y)
        transient=sample.instance_id.startswith('transition.')
        mask=ribbon*sample.strength*(.95 if transient else .55)
        self.add(sample,self.tint(mask,color))

    @lru_cache(maxsize=32)
    def particles(self,seed,rain):
        rng=random.Random(seed);count=135 if rain else 78
        return tuple((rng.random(),rng.random(),rng.uniform(.65,1.35),rng.uniform(.7,1.6),rng.random()) for _ in range(count))

    def precipitation(self,sample):
        if sample.strength<=0:return
        rain=sample.role=='rain_overlay';t=sample.time_seconds;speed=dict(sample.parameters)['speed'];w,h=self.size
        layers=[Image.new('RGBA',self.size) for _ in range(2)];draws=[ImageDraw.Draw(layer) for layer in layers]
        if rain:
            # The near rain carries a slight cool exposure veil as well as
            # streaks, so a storm does not become brighter than the sunny shot.
            veil=(.72+.28*(1-self.y))*sample.strength*.70
            for x0,y0,x1,y1 in self.protected_regions:
                veil=np.where((self.x>x0)&(self.x<x1)&(self.y>y0)&(self.y<y1),veil*.35,veil)
            layers[0].alpha_composite(self.tint(veil,(25,43,61)))
        for index,(x,y,rate,radius,phase) in enumerate(self.particles(sample.seed,rain)):
            depth=1 if index%4==0 else 0
            fall=(.52+speed*.5) if rain else (.055+speed*.11)
            yy=(y+t*fall*rate*(1.3 if depth else .8))%1.15-.08
            xx=(x+t*(.035 if rain else .009)+.012*math.sin(t*.6+phase*8))%1.1-.05
            # The centre of the photograph remains readable; edges keep a few
            # near flakes/streaks so depth stays visible around the print.
            protect=.35 if any(x0<xx<x1 and y0<yy<y1 for x0,y0,x1,y1 in self.protected_regions) else 1
            a=round(min(220,690*sample.strength)*protect*(.9 if depth else .65))
            px,py=xx*w,yy*h
            if rain:
                length=h*(.032 if depth else .016)*rate
                draws[depth].line((px,py,px-length*.20,py+length),fill=(208,227,241,a),width=max(1,round(w/1280*(1.1 if depth else .65))))
            else:
                r=w/1280*radius*(1.8 if depth else .7)
                draws[depth].ellipse((px-r,py-r,px+r,py+r),fill=(245,248,252,a))
        layers[0].alpha_composite(layers[1].filter(ImageFilter.GaussianBlur(w/1280*.75)))
        self.add(sample,layers[0])
