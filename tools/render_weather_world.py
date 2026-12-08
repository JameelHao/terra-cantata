"""Render deterministic Cycles weather passes, sequentially and resumably."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
from fractions import Fraction
import bpy
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from terra_cantata.weather.library import WeatherLibrary
from terra_cantata.weather.sequence import compile_journey
from terra_cantata.adapters.blender.weather import WorldWeatherRenderer


def read(path):return json.loads(Path(path).read_text())
def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def write(path,value):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');temp.replace(path)


def requests(spec,library):
    journey=compile_journey(read(spec['baseline']),spec['stops'],library,fps=spec['fps'])
    for f in range(spec['frame_count']):
        t=Fraction(f,spec['fps']);v=journey.active(t)
        if not v or t<v.arrival:continue
        frame=v.weather_frame(t)
        if not any(e.space=='world_3d' and e.role!='sunlight' and e.strength>.0001 for e in frame.effects):continue
        yield f'journey_{f:04d}',v.id.removeprefix('clip-'),round(journey.source_time(t)*spec['fps'])+1,frame
    g=spec['gallery'];n=round(g['segment_seconds']*g['native_fps'])
    for index,(old,new) in enumerate(g['pairs']):
        start=Fraction(index)*Fraction(str(g['segment_seconds']))
        plan=library.compile(old,new,at=start+Fraction(str(g['trigger_seconds'])),seed=2026)
        for f in range(n+1):
            t=start+Fraction(f,g['native_fps'])
            yield f'gallery_{index:02d}_{f:03d}','lake-maggiore',spec['anchors']['lake-maggiore']['reference_frame'],plan.evaluate(t)


def main():
    p=argparse.ArgumentParser();p.add_argument('--spec',type=Path,required=True);p.add_argument('--proof',action='store_true');p.add_argument('--group',choices=('all','journey','gallery'),default='all');args=p.parse_args(sys.argv[sys.argv.index('--')+1:])
    spec=read(args.spec);library=WeatherLibrary(read(spec['library']))
    if digest(spec['library'])!=spec['library_sha256'] or digest(spec['source_blend'])!=spec['source_blend_sha256']:raise ValueError('Weather/source scene changed')
    files=[Path(__file__),ROOT/'src/terra_cantata/adapters/blender/weather.py',ROOT/'src/terra_cantata/adapters/blender/cloud_geometry.py',ROOT/'src/terra_cantata/weather/sequence.py',ROOT/'src/terra_cantata/weather/composition.py',ROOT/'src/terra_cantata/weather/library.py']
    provenance={'spec':digest(args.spec),'blender':bpy.app.version_string,**{str(f.relative_to(ROOT)):digest(f) for f in files}}
    fingerprint=hashlib.sha256(json.dumps(provenance,sort_keys=True).encode()).hexdigest()
    out=args.spec.parent/'world'/('cycles-'+fingerprint[:12]);out.mkdir(parents=True,exist_ok=True);manifest=out/'manifest.json'
    previous=read(manifest) if manifest.exists() else {}
    jobs=list(requests(spec,library));keys=[j[0] for j in jobs]
    report={'status':'rendering','fingerprint':fingerprint,'provenance':provenance,'source_blend_sha256':spec['source_blend_sha256'],
            'engine':'CYCLES','device':'METAL','resolution':spec['world_pass_resolution'],'samples':spec['world_pass_samples'],
            'occlusion':'64 x 64 local terrain heightfield, sampled from the original Blender geometry; holdout',
            'ground_light':'Approved cached Cycles world pass; weather light affects native volumes/particles',
            'gallery_native_fps':spec['gallery']['native_fps'],'journey_native_fps':spec['fps'],
            'required_frames':keys,'frames_directory':str(out),'rendered':previous.get('rendered',{})}
    write(manifest,report);write(out.parent/'latest.json',{'manifest':str(manifest)})
    selected=jobs
    if args.group!='all':selected=[j for j in selected if j[0].startswith(args.group)]
    if args.proof:
        chosen={'journey_0216','journey_0838','journey_1284','gallery_00_050','gallery_02_050','gallery_03_050','gallery_06_025'}
        selected=[j for j in selected if j[0] in chosen]
    renderer=WorldWeatherRenderer(bpy.context.scene,library.registry,spec['anchors'],resolution=spec['world_pass_resolution'],samples=spec['world_pass_samples'])
    begun=time.monotonic();done=0
    for key,anchor,source_frame,frame in selected:
        path=out/(key+'.png');cached=report['rendered'].get(key)
        if cached and path.exists() and digest(path)==cached['sha256']:continue
        renderer.begin(anchor,source_frame);actors=renderer.apply(frame)
        bpy.context.scene.render.filepath=str(path);start=time.monotonic();bpy.ops.render.render(write_still=True)
        report['rendered'][key]={'sha256':digest(path),'seconds':round(time.monotonic()-start,3),'source_frame':source_frame,'anchor':anchor,
                                'phase':frame.phase,'actors':actors,'world_roles':sorted({e.role for e in frame.active_effects if e.space=='world_3d'})}
        write(manifest,report);done+=1
        if done%24==0 or args.proof:print('WEATHER_PROGRESS',len(report['rendered']),len(keys),'elapsed',round(time.monotonic()-begun),key,flush=True)
    report['status']='complete' if all(k in report['rendered'] for k in keys) else 'partial'
    write(manifest,report);print('WEATHER_READY',str(manifest),report['status'],flush=True)

if __name__=='__main__':main()
