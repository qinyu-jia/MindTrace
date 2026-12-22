"""Encode the public transport only. Original research JPEGs stay untouched."""
import argparse
import subprocess
from tools.export_workbench import MATCH, ROOT, catalog_entry


def encode(ffmpeg):
    target = ROOT/'publish'/'mindtrace'/'footage'
    target.mkdir(exist_ok=True, parents=True)
    match = catalog_entry(MATCH)
    assert match['fps']==17.5 and match['frames']==1050
    for player in match['players']:
        seat = player['id']
        subprocess.run([ffmpeg,'-loglevel','error','-y','-f','mjpeg','-framerate','35/2',
            '-i',str(MATCH/(seat+'.jpgs')),'-c:v','libx264','-crf','26','-pix_fmt','yuv420p',
            '-bf','0','-g','14','-sc_threshold','0','-preset','medium','-f','segment',
            '-segment_time','4','-reset_timestamps','1',str(target/(seat+'-%d.mp4'))],check=True)
        assert len(list(target.glob(seat+'-*.mp4'))) == 15


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--ffmpeg',default='ffmpeg')
    encode(parser.parse_args().ffmpeg)
