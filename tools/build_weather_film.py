"""One command, one Blender worker: prepare, render, compose and verify."""
import argparse,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--prepare-only',action='store_true');p.add_argument('--skip-prepare',action='store_true');args=p.parse_args()
if not args.skip_prepare:subprocess.run([sys.executable,str(ROOT/'tools/prepare_weather_complete.py')],cwd=ROOT,check=True)
spec_path=ROOT/'artifacts/weather-complete-v1/spec.json';spec=json.loads(spec_path.read_text())
if not args.prepare_only:
    subprocess.run(['blender','--background','--factory-startup','--python',str(ROOT/'tools/render_weather_content.py'),'--','--spec',str(spec_path)],cwd=ROOT,check=True)
    subprocess.run(['blender','--background','--factory-startup',spec['source_blend'],'--python',str(ROOT/'tools/render_weather_world.py'),'--','--spec',str(spec_path)],cwd=ROOT,check=True)
    subprocess.run([sys.executable,str(ROOT/'tools/assemble_weather_complete.py'),'--spec',str(spec_path)],cwd=ROOT,check=True)
    subprocess.run([sys.executable,str(ROOT/'tools/review_weather_complete.py'),'--spec',str(spec_path)],cwd=ROOT,check=True)
