"""Compile installer/SharedEfb.cs with a test program (the installers' own compiler, .NET Framework csc) and run it
against a scratch Community folder in build/installer-test. Run tools/build.py first.

usage: python -I tools/test/run_installer_test.py
"""
import os
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(os.path.dirname(here))
build = os.path.join(root, 'build')
os.makedirs(build, exist_ok=True)
exe = os.path.join(build, 'SharedEfbTest.exe')
csc = os.path.join(os.environ['WINDIR'], 'Microsoft.NET', 'Framework64', 'v4.0.30319', 'csc.exe')
subprocess.run([csc, '/nologo', '/out:' + exe, os.path.join(root, 'installer', 'SharedEfb.cs'),
                os.path.join(here, 'SharedEfbTest.cs')], check=True)
r = subprocess.run([exe, os.path.join(root, 'dist', 'jetways-efb'), os.path.join(build, 'installer-test')])
sys.exit(r.returncode)
