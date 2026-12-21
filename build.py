# -*- coding: utf-8 -*-
"""
Build the Windows executable: dist/PT4toH2note.exe (one file, no console window).

    python -m pip install -r requirements.txt pyinstaller
    python build.py

The icon is drawn with Pillow (same spade icon the window uses) into build/.
When frozen, the app resolves its default input/output folders next to the
.exe (see BASE in conversor_gui.py), not in PyInstaller's temp folder.
"""
import os
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)


def main():
    os.chdir(AQUI)
    build = os.path.join(AQUI, 'build')
    os.makedirs(build, exist_ok=True)
    from conversor_gui import dibujar_icono
    ico = os.path.join(build, 'PT4toH2note.ico')
    dibujar_icono(256).save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    subprocess.check_call([
        sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--windowed',
        '--name', 'PT4toH2note', '--icon', ico,
        # Pillow pulls in numpy when it is installed; the app doesn't use it (33 MB -> 21 MB)
        '--exclude-module', 'numpy',
        '--distpath', os.path.join(AQUI, 'dist'), '--workpath', build, '--specpath', build,
        os.path.join(AQUI, 'PT4toH2note.pyw'),
    ])
    print('\nOK ->', os.path.join(AQUI, 'dist', 'PT4toH2note.exe'))


if __name__ == '__main__':
    main()
