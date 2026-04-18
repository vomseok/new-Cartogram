"""
plugin.py — KSC-CPEM QGIS plugin class

- Processing Provider 등록 (5개 알고리즘)
- 도구바 버튼: 위저드 다이얼로그 실행
- 메뉴 등록: Raster/Vector → KSC-CPEM
"""
from __future__ import annotations
import os
from qgis.PyQt.QtCore import QCoreApplication
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction
from qgis.core import QgsApplication
from .provider import KSCCPEMProvider


class KSCCPEMPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.plugin_dir = os.path.dirname(__file__)
        self.provider: KSCCPEMProvider | None = None
        self.action: QAction | None = None

    # ------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------
    def initGui(self):
        # 1) Processing Provider 등록
        self.provider = KSCCPEMProvider()
        QgsApplication.processingRegistry().addProvider(self.provider)

        # 2) 도구바 버튼
        icon_path = os.path.join(self.plugin_dir, "icons", "ksc_cpem.svg")
        self.action = QAction(
            QIcon(icon_path),
            self.tr("KSC-CPEM: 정책효과 판정 위저드"),
            self.iface.mainWindow(),
        )
        self.action.triggered.connect(self.run_wizard)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToVectorMenu(
            self.tr("&KSC-CPEM"), self.action,
        )

    def unload(self):
        if self.provider:
            QgsApplication.processingRegistry().removeProvider(self.provider)
            self.provider = None
        if self.action:
            self.iface.removePluginVectorMenu(self.tr("&KSC-CPEM"), self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action = None

    # ------------------------------------------------------------
    def run_wizard(self):
        # lazy import (PyQt 의존성을 최소화)
        from .gui.launcher_dialog import LauncherDialog
        dlg = LauncherDialog(self.iface.mainWindow(), iface=self.iface)
        dlg.exec_()

    # ------------------------------------------------------------
    @staticmethod
    def tr(text: str) -> str:
        return QCoreApplication.translate("KSCCPEM", text)
