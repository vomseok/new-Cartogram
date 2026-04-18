"""
provider.py - KSC-CPEM Processing Provider.

Registers 8 Processing algorithms. QGIS 3.22+, Python 3.9+ compatible.
"""
from __future__ import annotations

import os

from qgis.PyQt.QtGui import QIcon
from qgis.core import QgsProcessingProvider

from .algorithms.alg_build_tmatrix import BuildTMatrixAlgorithm
from .algorithms.alg_compute_indices import ComputeIndicesAlgorithm
from .algorithms.alg_cartogram import CartogramAlgorithm
from .algorithms.alg_validate import ValidateAlgorithm
from .algorithms.alg_run_all import FullAssessmentAlgorithm
from .algorithms.alg_fetch_od import FetchODAlgorithm
from .algorithms.alg_overlay_routes import OverlayRoutesAlgorithm
from .algorithms.alg_combine_modes import CombineModesAlgorithm


class KSCCPEMProvider(QgsProcessingProvider):

    def loadAlgorithms(self):
        self.addAlgorithm(BuildTMatrixAlgorithm())
        self.addAlgorithm(ComputeIndicesAlgorithm())
        self.addAlgorithm(CartogramAlgorithm())
        self.addAlgorithm(ValidateAlgorithm())
        self.addAlgorithm(FullAssessmentAlgorithm())
        self.addAlgorithm(FetchODAlgorithm())
        self.addAlgorithm(OverlayRoutesAlgorithm())
        self.addAlgorithm(CombineModesAlgorithm())

    def id(self):
        return "ksc_cpem"

    def name(self):
        return "KSC-CPEM"

    def longName(self):
        return "KSC-CPEM: Cartogram-based Policy Evaluation Model"

    def icon(self):
        icon_path = os.path.join(os.path.dirname(__file__), "icons", "ksc_cpem.svg")
        if os.path.exists(icon_path):
            return QIcon(icon_path)
        return QgsProcessingProvider.icon(self)
