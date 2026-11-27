"""Patches the mkxp-z Android wrapper so RPGM Player can launch it with a game folder."""
import sys

p = 'rgss-src/android/app/src/main/java/com/mkxpz/MainActivity.java'
s = open(p, encoding='utf-8').read()

anchor = '        // Restore the FPS overlay toggle.'
if anchor not in s:
    sys.exit('patch_rgss: anchor not found in MainActivity.java')

inject = '''        // RPGM Player: a game folder passed by the launcher wins over the saved one.
        String rpgmGamePath = getIntent() != null ? getIntent().getStringExtra("game_path") : null;
        if (rpgmGamePath != null && new File(rpgmGamePath).isDirectory()) {
            GAME_PATH = rpgmGamePath;
        }

'''
if 'rpgmGamePath' not in s:
    s = s.replace(anchor, inject + anchor, 1)
open(p, 'w', encoding='utf-8').write(s)
print('patch_rgss: MainActivity patched')
