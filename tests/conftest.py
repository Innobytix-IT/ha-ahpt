"""Gemeinsamer pytest-Setup.

Dieser conftest macht zwei Dinge:

1. Haengt das Repo-Root an sys.path, damit `custom_components.ahpt`
   als Package importierbar ist.
2. Stubbt Home-Assistant-Module minimal, damit `custom_components/
   ahpt/__init__.py` ohne eine echte HA-Installation ladbar ist. Diese
   Stubs sind ausreichend, um die reinen Logik-Module (umschlag,
   webdav-Parser, const, krypto) zu testen -- fuer tatsaechliche
   HA-Integration gibt es spaeter pytest-homeassistant-custom-component.

In HA selbst werden diese Stubs nie wirksam, dort gibt es die echten
Module.
"""

import os
import sys
from unittest.mock import MagicMock

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
sys.path.insert(0, REPO)

# HA-Module stubben. MagicMock antwortet auf jeden Attributzugriff mit
# einem weiteren MagicMock -- fuer Import-Zeit ist das genug.
_HA_MODULE_NAMEN = [
    "homeassistant",
    "homeassistant.config_entries",
    "homeassistant.core",
    "homeassistant.helpers",
    "homeassistant.helpers.aiohttp_client",
    "homeassistant.helpers.selector",
    "homeassistant.helpers.storage",
    "homeassistant.helpers.issue_registry",
]
for name in _HA_MODULE_NAMEN:
    if name not in sys.modules:
        sys.modules[name] = MagicMock()
