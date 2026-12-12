"""Development setup in one step (MSFS must be closed): copy the records package (airport override, the record
jetways and our copies of FlyTampa's statics placed as scenery, and every jetway copy) from a build into Community.
FlyTampa's own files are not changed. Then start MSFS, Developer Mode, open project/yssy-jetways.xml, Build All.

usage: python dev_install.py [build folder, default build/dev]   |   python dev_install.py --remove
"""
import os
import shutil
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
LC = os.path.join(os.environ['LOCALAPPDATA'], 'Packages', 'Microsoft.Limitless_8wekyb3d8bbwe', 'LocalCache')
COMMUNITY = os.path.join(LC, 'Packages', 'Community')
NAME = 'zz-yssy-jetways-records'

if 'FlightSimulator' in subprocess.run(['tasklist'], capture_output=True, text=True).stdout:
    sys.exit('close MSFS first')
dst = os.path.join(COMMUNITY, NAME)
if os.path.isdir(dst):
    shutil.rmtree(dst)
# a new airport / scenery package: MSFS rebuilds its scenery index for it
for f in ('flytampa-airport-yssy-sydney-kingsford-smith.dat', NAME + '.dat'):
    p = os.path.join(LC, 'SceneryIndexes', f)
    if os.path.isfile(p):
        os.remove(p)
if '--remove' in sys.argv:
    print('removed', dst)
else:
    build = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(here), 'build', 'dev')
    shutil.copytree(os.path.join(build, 'records', NAME), dst)
    print('copied', dst)
