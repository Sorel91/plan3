from setuptools import setup
from setuptools.command.build_py import build_py
import subprocess,sys
class Build(build_py):
 def run(self):
  subprocess.check_call([sys.executable,'preprocess.py'])
  super().run()
setup(name='atelier-resplan-data',version='0.1.0',packages=['resplan_data'],package_data={'resplan_data':['catalog.sqlite']},cmdclass={'build_py':Build})
