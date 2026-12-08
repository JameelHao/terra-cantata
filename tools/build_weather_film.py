"""Build the full animated journey, with one Blender worker at a time."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT=ROOT/'artifacts/weather-complete-v2'
DEFAULT_SPRITES=ROOT/'artifacts/cloud-choreography-v2/sprites/manifest.json'


def cloud_assets_ready(manifest):
    if not manifest.exists():return False
    try:
        sprites=json.loads(manifest.read_text())['sprites']
        if len(sprites)!=4:return False
        for item in sprites:
            with Path(item['path']).open('rb') as stream:
                if hashlib.file_digest(stream,'sha256').hexdigest()!=item['sha256']:return False
        return True
    except (OSError,KeyError,ValueError):return False


def render_commands(spec_path,spec,kind):
    """Keep Blender source loading and the requested output group consistent."""
    commands=[]
    if kind!='gallery':
        commands.append(['blender','--background','--factory-startup','--python',str(ROOT/'tools/render_weather_content.py'),'--','--spec',str(spec_path)])
    commands.append(['blender','--background','--factory-startup',spec['source_blend'],'--python',str(ROOT/'tools/render_weather_world.py'),'--','--spec',str(spec_path),'--group','all' if kind=='both' else kind])
    for script in ('assemble_weather_complete.py','review_weather_complete.py'):
        commands.append([sys.executable,str(ROOT/'tools'/script),'--spec',str(spec_path),'--kind',kind])
    return commands


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--output',type=Path,default=DEFAULT_OUTPUT)
    p.add_argument('--cloud-sprites',type=Path,default=DEFAULT_SPRITES)
    p.add_argument('--kind',choices=('journey','gallery','both'),default='journey')
    p.add_argument('--prepare-only',action='store_true',help='Write the composition spec without starting Blender')
    p.add_argument('--skip-prepare',action='store_true',help='Resume the existing spec without modifying its inputs')
    p.add_argument('--dry-run',action='store_true',help='Print the render commands for an existing spec; run nothing')
    args=p.parse_args();spec_path=args.output.resolve()/'spec.json'
    if args.dry_run:
        spec=json.loads(spec_path.read_text())
        print(json.dumps({'spec':str(spec_path),'commands':render_commands(spec_path,spec,args.kind)},ensure_ascii=False,indent=2))
        return
    if not args.skip_prepare:
        if not cloud_assets_ready(args.cloud_sprites):
            if args.prepare_only:
                p.error('--prepare-only requires existing cloud sprites; it never starts Blender')
            subprocess.run(['blender','--background','--factory-startup','--python',str(ROOT/'tools/render_cloud_bank_assets.py'),'--','--output',str(args.cloud_sprites.resolve().parent)],cwd=ROOT,check=True)
        subprocess.run([sys.executable,str(ROOT/'tools/prepare_weather_complete.py'),'--output',str(spec_path.parent),'--cloud-sprites',str(args.cloud_sprites.resolve())],cwd=ROOT,check=True)
    spec=json.loads(spec_path.read_text())
    if args.kind!='journey' and len(spec.get('screen_cloud_source',{}))!=2:
        p.error('The optional legacy anthology requires its two terrain-weather-v2 cloud layers')
    if args.prepare_only:return
    for command in render_commands(spec_path,spec,args.kind):
        subprocess.run(command,cwd=ROOT,check=True)


if __name__=='__main__':main()
