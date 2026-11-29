import re
from pathlib import Path
from setuptools import setup


package_name = 'nav2_fault_inject'

# PyPI shows the README; relative links are made absolute so they work there
_url = 'https://github.com/darshmenon/nav2_fault_inject'
_readme = (Path(__file__).parent / 'README.md').read_text(encoding='utf-8')
_readme = re.sub(r'(!\[[^\]]*\]\()(?!https?:|#)', rf'\1{_url}/raw/main/', _readme)
_readme = re.sub(r'((?<!!)\[[^\]]*\]\()(?!https?:|#|mailto:)', rf'\1{_url}/blob/main/', _readme)

setup(
    name=package_name,
    version='0.2.3',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools', 'pyyaml'],
    zip_safe=True,
    maintainer='darshmenon',
    maintainer_email='darshmenon02@gmail.com',
    description='Pause nodes of a running ROS 2 stack to test that it notices and recovers.',
    long_description=_readme,
    long_description_content_type='text/markdown',
    license='Apache-2.0',
    entry_points={'console_scripts': ['nav2_fault_inject = nav2_fault_inject.cli:main']},
)
