"""Prepare the full six-stop host and album-free weather anthology."""
import argparse
import json
from dataclasses import asdict
from pathlib import Path
from design_date_studies import ROOT, Studies, compile_wheel, photo_date, read, sha256
from terra_cantata.weather.library import WeatherLibrary
from terra_cantata.weather.sequence import compile_journey

DEFAULT_OUT=ROOT/'artifacts/weather-complete-v2'
STOPS=[('clip-como','Como','overcast'),('clip-salzburg','Salzburg','overcast'),('clip-hallstatt','Hallstatt','overcast'),('clip-neuschwanstein','Neuschwanstein','snow'),('clip-turin','Turin','partly_cloudy'),('clip-lake-maggiore','Lake Maggiore','sunny')]
PAIRS=[('overcast','sunny'),('sunny','overcast'),('sunny','rain'),('sunny','snow'),('rain','sunny'),('snow','partly_cloudy'),('rain','snow'),('snow','rain')]

def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value,ensure_ascii=False,indent=2,default=str)+'\n')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,default=DEFAULT_OUT)
    parser.add_argument('--reuse-content',type=Path,default=ROOT/'artifacts/weather-complete-v1/spec.json')
    parser.add_argument('--cloud-sprites',type=Path,default=ROOT/'artifacts/cloud-choreography-v2/sprites/manifest.json')
    args=parser.parse_args();OUT=args.output.resolve()
    if (OUT/'spec.json').exists() and read(OUT/'spec.json').get('version')==1:
        raise ValueError('Keep the historical v1 composition intact; choose another output directory')
    sprites=args.cloud_sprites.resolve()
    if not sprites.exists():
        raise ValueError('Cloud sprites are missing; run build_weather_film.py to render assets before preparing')
    if any(sha256(s['path'])!=s['sha256'] for s in read(sprites)['sprites']):
        raise ValueError('Cloud sprite asset checksum mismatch')
    OUT.mkdir(parents=True,exist_ok=True)
    library_path=ROOT/'presets/weather-library.v1.json';library=WeatherLibrary(read(library_path))
    baseline=read(ROOT/'examples/alps-six-stops/expected-cues.json')
    project=read(ROOT/'examples/alps-six-stops/project.json');bindings=read(ROOT/'.local/asset-bindings.json')
    base_path=Path(bindings['legacy_root'])/'renders/production-v11-2/base-render-status.json';base=read(base_path)
    if base['status']!='complete':raise ValueError('Approved Cycles world render is incomplete')
    stops=[dict(clip_id=c,place=p,weather=w,cloud_motion=k) for (c,p,w),k in zip(STOPS,('gather','part','gather','gather','part','part'))]
    journey=compile_journey(baseline,stops,library,cloud_choreography=True)
    previous=read(args.reuse_content) if args.reuse_content.exists() else None
    spec={'version':2,'cloud_choreography':True,'cloud_sprites_manifest':str(sprites),'cloud_sprites_sha256':sha256(sprites),
          'fps':24,'resolution':[2560,1440],'world_pass_resolution':[1280,720],'world_pass_samples':16,
          'library':str(library_path),'library_sha256':sha256(library_path),'baseline':str(ROOT/'examples/alps-six-stops/expected-cues.json'),
          'source_blend':str(Path(bindings['legacy_root'])/'alps-production-v11-2.blend'),'source_blend_sha256':base['blend_sha256'],
          'base_manifest':str(base_path),'base_manifest_sha256':sha256(base_path),'stops':stops,
          'duration':float(journey.duration),'frame_count':round(journey.duration*24),'anchors':{},'visits':[],
          'weather_basis':{'sunny':'Lake Maggiore spring-clear-lake design','overcast':'Como and Salzburg: user-confirmed overcast; Hallstatt: existing cold-air design, not a confirmed weather observation','snow':'User-confirmed snowfall in Germany','rain':'Anthology demonstration only; not added to the journey'},
          'gallery':{'fps':24,'native_fps':12,'segment_seconds':5.5,'trigger_seconds':.75,'pairs':PAIRS,'duration':len(PAIRS)*5.5}}
    renderer=Studies(ROOT/'.local/date-design/fonts')
    wheel=compile_wheel(project,read(ROOT/'presets/combination-wheel.v2.json'))
    date=read(ROOT/'artifacts/almanac-motion-v1/spec.json');date.update(duration=spec['duration'],frame_count=spec['frame_count'],cues=[],kind='Full journey: actual EXIF dates; turn only changed digits')
    date.pop('unique_date_states',None)
    for i,(visit,stop) in enumerate(zip(journey.visits,wheel.stops)):
        cue=baseline['clips'][visit.id];key=visit.id.removeprefix('clip-')
        reference=round((cue['photo_start']+.9)*24)+1
        spec['anchors'][key]={'flag':visit.place,'reference_frame':reference}
        asset=project['sequence']['clips'][i]['photo_asset_ids'][0];path=Path(bindings['assets'][asset]);capture=photo_date(path)
        expected=next(a['sha256'] for a in project['assets'] if a['id']==asset)
        if sha256(path)!=expected:raise ValueError('Photo changed: '+asset)
        place=next(p for p in project['places'] if p['id']==stop.place_id)
        layers=renderer.almanac_layers(path,stop,i,len(STOPS),place);art={}
        for name,im in layers.items():
            target=OUT/'artwork'/f'{key}-{name}.png';target.parent.mkdir(exist_ok=True);im.save(target);art[name]={'path':str(target),'sha256':sha256(target)}
        crop=layers['photo'].getbbox();texture=OUT/'artwork'/f'{key}-card.png';layers['photo'].crop(crop).save(texture)
        card={'duration':1,'fps':24,'resolution':spec['resolution'],'camera_z':20,'lens_mm':50,'sensor_width_mm':36,
              'texture':str(texture),'texture_sha256':sha256(texture),'crop':list(crop),'reveal':[0,.5],
              'motion':{'start_z':8.25,'settled_z':8.8,'start_yaw':-10,'settled_yaw':-2.4,'start_scale':.96,'start_drop':.018}}
        card_path=OUT/'cards'/key/'spec.json';write(card_path,card)
        # Reuse unchanged layers independently: translating a caption does not
        # invalidate a photo-only native card pass.
        if previous:
            old=next(v for v in previous['visits'] if v['id']==visit.id)
            for name,layer in art.items():
                cached=old['art'].get(name)
                if cached and cached['sha256']==layer['sha256'] and sha256(cached['path'])==layer['sha256']:
                    art[name]=cached
            old_card=read(old['card_spec'])
            comparable=dict(card,texture=old_card['texture'])
            if comparable==old_card and sha256(old_card['texture'])==old_card['texture_sha256']:
                card_path=Path(old['card_spec'])
        spec['visits'].append({'id':visit.id,'anchor':key,'name':visit.place,'label':place['name'],
            'travel':float(visit.travel),'arrival':float(visit.arrival),'departure':float(visit.departure),
            'source_arrival':float(visit.source_arrival),'source_departure':float(visit.source_departure),
            'weather':visit.weather,'recipe':visit.plan.recipe_id,'weather_start':float(visit.plan.start),'lead_end':float(visit.plan.start+visit.plan.lead_end),
            'photo_open':float(visit.photo_open),'photo_full':float(visit.photo_full),'photo_fade':float(visit.photo_fade),'photo_end':float(visit.photo_end),
            'art':art,'card_spec':str(card_path),'capture':capture,'cloud_motion':asdict(visit.cloud_motion)})
        date['cues'].append({'asset_id':asset,'date':capture['date'],'settled_at':0 if i==0 else float(visit.arrival)+date['turn_seconds'],
                            'place':visit.place,'photo_sha256':sha256(path),'capture':capture})
    spec['closing']=float(journey.closing)
    # Only the optional historical anthology uses the old whole-frame veils.
    # The full v2 journey uses independently moving cloud banks exclusively.
    spec['screen_cloud_source']={}
    for layer in ('background','foreground'):
        latest=ROOT/'artifacts/terrain-weather-v2'/layer/'latest.json'
        if latest.exists():spec['screen_cloud_source'][layer]=read(latest)['manifest']
    date_path=OUT/'date/spec.json';write(date_path,date)
    if previous and read(previous['date_spec'])==date:
        date_path=Path(previous['date_spec'])
    spec['date_spec']=str(date_path)
    spec['route_contract']={'base':'original animated Cycles beauty, never fixed study frames',
        'flights':'every original source frame, unchanged speed',
        'trail':'original terrain-following moving tail, fades behind the leading point',
        'closing':'all original 96 panorama frames with all visited flags',
        'weather':'arrival only; clear before the next geographic flight'}
    write(OUT/'spec.json',spec)
    print(json.dumps({'spec':str(OUT/'spec.json'),'seconds':spec['duration'],'frames':spec['frame_count'],'gallery_seconds':spec['gallery']['duration'],'visits':[{k:v[k] for k in ('name','arrival','photo_open','departure','recipe')} for v in spec['visits']]},ensure_ascii=False))

if __name__=='__main__':main()
