"""pytest-Wrapper um das Noise-IK-Testvektor-Skript.

`pruefe_krypto.py` ist das urspruengliche Standalone-Skript aus dem
AHPT-Haupt-Repo. Es rechnet den vollstaendigen IK-Handshake,
Transportnachrichten und Fehlerfaelle gegen die offiziellen
Testvektoren (`ik_vektoren.json`) nach.

Hier nur als Subprozess gefahren, damit CI den Rueckgabecode sieht.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import os
import subprocess
import sys


def test_noise_ik_vektoren():
    """krypto.py muss alle Noise-IK-Testvektoren bit-genau treffen."""
    hier = os.path.dirname(os.path.abspath(__file__))
    skript = os.path.join(hier, "pruefe_krypto.py")
    ergebnis = subprocess.run(
        [sys.executable, skript],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert ergebnis.returncode == 0, (
        f"Noise-IK-Testvektoren scheitern. "
        f"Stdout:\n{ergebnis.stdout}\nStderr:\n{ergebnis.stderr}"
    )
