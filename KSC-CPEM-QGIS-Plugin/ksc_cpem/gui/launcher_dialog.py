"""
launcher_dialog.py — KSC-CPEM 위저드 다이얼로그

도구바 아이콘을 누르면 뜨는 단일 다이얼로그.
입력 위젯을 모아 한 번에 받고, [실행] 버튼으로 종합 알고리즘을 호출한다.
"""
from __future__ import annotations
import os

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFileDialog,
    QLineEdit, QComboBox, QDoubleSpinBox, QMessageBox, QFrame,
    QGroupBox, QFormLayout, QDialogButtonBox,
)
from qgis.gui import QgsMapLayerComboBox, QgsFieldComboBox
from qgis.core import (
    QgsProject, QgsMapLayerProxyModel, QgsFieldProxyModel,
    QgsApplication,
)
import processing


class LauncherDialog(QDialog):
    def __init__(self, parent=None, iface=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("KSC-CPEM — 정책효과 판정 위저드")
        self.setMinimumWidth(560)

        layout = QVBoxLayout(self)

        # 헤더
        header = QLabel(
            "<h3>KSC-CPEM 정책효과 평가</h3>"
            "<p>지역 레이어와 두 시나리오의 OD 시간행렬(CSV)을 입력하면, "
            "4대 지표(SCI·ENLI·DEI·IPEI), 카토그램, 6가지 검증을 한 번에 산출합니다.</p>")
        header.setWordWrap(True)
        layout.addWidget(header)

        # ── 입력 그룹
        gb_in = QGroupBox("1. 입력")
        f_in = QFormLayout(gb_in)
        self.layer_cmb = QgsMapLayerComboBox()
        self.layer_cmb.setFilters(QgsMapLayerProxyModel.PointLayer | QgsMapLayerProxyModel.PolygonLayer)

        self.name_cmb = QgsFieldComboBox(); self.name_cmb.setFilters(QgsFieldProxyModel.String | QgsFieldProxyModel.Numeric)
        self.pop0_cmb = QgsFieldComboBox(); self.pop0_cmb.setFilters(QgsFieldProxyModel.Numeric)
        self.pop1_cmb = QgsFieldComboBox(); self.pop1_cmb.setFilters(QgsFieldProxyModel.Numeric)
        self.area_cmb = QgsFieldComboBox(); self.area_cmb.setFilters(QgsFieldProxyModel.Numeric); self.area_cmb.setAllowEmptyFieldName(True)

        self.layer_cmb.layerChanged.connect(self.name_cmb.setLayer)
        self.layer_cmb.layerChanged.connect(self.pop0_cmb.setLayer)
        self.layer_cmb.layerChanged.connect(self.pop1_cmb.setLayer)
        self.layer_cmb.layerChanged.connect(self.area_cmb.setLayer)
        if self.layer_cmb.currentLayer():
            for c in [self.name_cmb, self.pop0_cmb, self.pop1_cmb, self.area_cmb]:
                c.setLayer(self.layer_cmb.currentLayer())

        f_in.addRow("지역 레이어", self.layer_cmb)
        f_in.addRow("지역명 필드", self.name_cmb)
        f_in.addRow("p⁰ 인구 필드", self.pop0_cmb)
        f_in.addRow("p¹ 인구 필드", self.pop1_cmb)
        f_in.addRow("면적 필드 (선택)", self.area_cmb)

        self.t0_edit = self._file_picker("T⁰ OD CSV 선택")
        self.t1_edit = self._file_picker("T¹ OD CSV 선택")
        f_in.addRow("T⁰ CSV", self.t0_edit["wrap"])
        f_in.addRow("T¹ CSV", self.t1_edit["wrap"])
        layout.addWidget(gb_in)

        # ── 옵션 그룹
        gb_opt = QGroupBox("2. 모델 옵션")
        f_opt = QFormLayout(gb_opt)
        self.carto_mode = QComboBox()
        self.carto_mode.addItems(["Point + Buffer (안정적)", "Polygon deformation (Dougenik)"])
        f_opt.addRow("카토그램 모드", self.carto_mode)

        self.w_t = self._spin(0.4); self.w_p = self._spin(0.4); self.w_e = self._spin(0.2)
        wrow = QHBoxLayout()
        wrow.addWidget(QLabel("ω_t")); wrow.addWidget(self.w_t)
        wrow.addWidget(QLabel("ω_p")); wrow.addWidget(self.w_p)
        wrow.addWidget(QLabel("ω_e")); wrow.addWidget(self.w_e)
        wwrap = QFrame(); wwrap.setLayout(wrow)
        f_opt.addRow("IPEI 가중치", wwrap)

        self.beta_spin = self._spin(0.02, decimals=4, mx=1.0)
        f_opt.addRow("Hansen β (/min)", self.beta_spin)
        layout.addWidget(gb_opt)

        # ── 출력 그룹
        gb_out = QGroupBox("3. 출력")
        f_out = QFormLayout(gb_out)
        self.outdir_edit = self._dir_picker("출력 폴더 선택")
        f_out.addRow("출력 폴더", self.outdir_edit["wrap"])
        layout.addWidget(gb_out)

        # ── 버튼
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("종합 실행")
        bb.accepted.connect(self.run)
        bb.rejected.connect(self.reject)
        layout.addWidget(bb)

    # ---------- 위젯 helper ----------
    def _file_picker(self, caption):
        edit = QLineEdit()
        btn = QPushButton("…"); btn.setMaximumWidth(34)
        h = QHBoxLayout(); h.setContentsMargins(0,0,0,0)
        h.addWidget(edit); h.addWidget(btn)
        wrap = QFrame(); wrap.setLayout(h)
        def pick():
            path, _ = QFileDialog.getOpenFileName(self, caption, "", "CSV (*.csv)")
            if path: edit.setText(path)
        btn.clicked.connect(pick)
        return {"edit": edit, "wrap": wrap}

    def _dir_picker(self, caption):
        edit = QLineEdit()
        btn = QPushButton("…"); btn.setMaximumWidth(34)
        h = QHBoxLayout(); h.setContentsMargins(0,0,0,0)
        h.addWidget(edit); h.addWidget(btn)
        wrap = QFrame(); wrap.setLayout(h)
        def pick():
            path = QFileDialog.getExistingDirectory(self, caption, "")
            if path: edit.setText(path)
        btn.clicked.connect(pick)
        return {"edit": edit, "wrap": wrap}

    def _spin(self, default, mn=0.0, mx=1.0, decimals=2):
        s = QDoubleSpinBox(); s.setDecimals(decimals)
        s.setMinimum(mn); s.setMaximum(mx); s.setSingleStep(0.05); s.setValue(default)
        return s

    # ---------- 실행 ----------
    def run(self):
        layer = self.layer_cmb.currentLayer()
        if layer is None:
            QMessageBox.warning(self, "KSC-CPEM", "지역 레이어를 선택하세요."); return
        if not self.t0_edit["edit"].text() or not self.t1_edit["edit"].text():
            QMessageBox.warning(self, "KSC-CPEM", "T⁰ / T¹ CSV 를 모두 선택하세요."); return
        if not self.outdir_edit["edit"].text():
            QMessageBox.warning(self, "KSC-CPEM", "출력 폴더를 선택하세요."); return

        params = {
            "REGIONS":    layer,
            "NAME_FIELD": self.name_cmb.currentField(),
            "POP0_FIELD": self.pop0_cmb.currentField(),
            "POP1_FIELD": self.pop1_cmb.currentField(),
            "AREA_FIELD": self.area_cmb.currentField() or "",
            "T0_CSV":     self.t0_edit["edit"].text(),
            "T1_CSV":     self.t1_edit["edit"].text(),
            "CARTO_MODE": self.carto_mode.currentIndex(),
            "W_T": self.w_t.value(), "W_P": self.w_p.value(), "W_E": self.w_e.value(),
            "BETA": self.beta_spin.value(),
            "OUT_DIR": self.outdir_edit["edit"].text(),
        }
        try:
            res = processing.run("ksc_cpem:full_assessment", params)
            QMessageBox.information(self, "KSC-CPEM",
                f"완료. 결과 폴더:\n{res.get('OUT_DIR')}")
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "KSC-CPEM", f"실행 실패:\n{e}")
