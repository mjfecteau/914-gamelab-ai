"""Create deterministic synthetic color fixtures; no gameplay labels or training data."""
import argparse,hashlib,json,shutil,subprocess
from pathlib import Path
from PIL import Image

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    ffmpeg=shutil.which('ffmpeg')
    if not ffmpeg:raise RuntimeError('A CPU FFmpeg encoder is required for the synthetic fixture')
    args.output.mkdir(parents=True,mode=0o700,exist_ok=False)
    for name,color in [('red.png',(255,0,0)),('blue.png',(0,0,255))]:Image.new('RGB',(128,128),color).save(args.output/name)
    for name,first,second in [('red-blue.mp4','red','blue'),('blue-red.mp4','blue','red')]:
        subprocess.run([ffmpeg,'-hide_banner','-loglevel','error','-f','lavfi','-i','color=c='+first+':s=128x128:d=1:r=4','-f','lavfi','-i','color=c='+second+':s=128x128:d=1:r=4','-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]','-map','[v]','-c:v','libx264','-pix_fmt','yuv420p','-movflags','+faststart',str(args.output/name)],check=True)
    rows=[{'path':p.name,'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(args.output.iterdir())]
    (args.output/'manifest.json').write_text(json.dumps({'scope':'Synthetic color smoke fixtures only; no gameplay or training accuracy claim','files':rows},indent=2)+'\n')
    print(json.dumps(rows,indent=2))

if __name__=='__main__':main()
