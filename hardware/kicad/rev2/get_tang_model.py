"""Fetch Sipeed's 3D model of the Tang Nano 9K into 3d/Tang_Nano_9K_3672.step (git-ignored).

    python get_tang_model.py

The model (85 MB unpacked, Sipeed's, not ours to redistribute) comes from Sipeed's download
site, folder TANG/Nano 9K/5_3D_file, as a RAR: 7-Zip unpacks it. The board's footprint for J5
shows it at that path (gen_pcb.py); without it KiCad shows the sockets only.
"""
import os
import subprocess
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
URL = "https://dl.sipeed.com/fileList/TANG/Nano%209K/5_3D_file/Tang_Nano_9K_3672_step.rar"
OUT = os.path.join(HERE, "3d", "Tang_Nano_9K_3672.step")
SEVENZIP = "C:/Program Files/7-Zip/7z.exe"


def main():
    if os.path.exists(OUT):
        print("already there:", OUT)
        return
    tmp = tempfile.mkdtemp()
    rar = os.path.join(tmp, "tang.rar")
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(rar, "wb") as f:
        f.write(r.read())
    subprocess.run([SEVENZIP, "e", "-y", "-o" + os.path.dirname(OUT), rar, "Tang_Nano_9K_3672.step"],
                   check=True, capture_output=True)
    print("->", OUT, os.path.getsize(OUT), "bytes")


if __name__ == "__main__":
    main()
