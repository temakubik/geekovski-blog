import sys, pathlib
sys.path.insert(0, '/Users/user/Projects/geekovski-blog')
import tools.make_pins as mp

mp.HTML = mp.HTML.replace('https://geekovski.ru/assets/fonts.css', 'file:///tmp/fonts_local.css')

# mimic CLI: --only <slug> --force
sys.argv = ['make_pins.py', '--only', '2026-12-09-1000-anker-qi2-patent-philips', '--force']
mp.main()
