"""KSC-CPEM QGIS plugin entry point."""

def classFactory(iface):
    from .plugin import KSCCPEMPlugin
    return KSCCPEMPlugin(iface)
