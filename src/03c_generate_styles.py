from pathlib import Path

FINAL_RAS = Path("data/final_rasters")
FINAL_RAS.mkdir(parents=True, exist_ok=True)


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def write_qgis_paletted_qml(out_path: Path, entries: list[tuple[int, str, str]], band: int = 1):
    """Gera QML no modo Paletted/Unique Values (QGIS 3.x)."""
    palette_xml = "\n".join(
        f'        <paletteEntry value="{val}" color="{color}" label="{label}" alpha="255"/>'
        for val, label, color in entries
    )
    qml = f"""<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.34.0" styleCategories="Symbology">
  <pipe>
    <rasterrenderer type="paletted" band="{band}" alphaBand="-1" opacity="1">
      <colorPalette>
{palette_xml}
      </colorPalette>
    </rasterrenderer>
  </pipe>
</qgis>
"""
    out_path.write_text(qml, encoding="utf-8")


def write_qgis_pseudocolor_qml(
    out_path: Path,
    items: list[tuple[float, str, str, int]],
    band: int = 1,
    vmin: float = 0,
    vmax: float = 100,
    interpolation: str = "INTERPOLATED",
):
    """Gera QML no modo Singleband Pseudocolor (gradiente continuo)."""
    items_xml = "\n".join(
        f'          <item value="{val}" color="{color}" label="{label}" alpha="{alpha}"/>'
        for val, label, color, alpha in items
    )
    qml = f"""<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.34.0" styleCategories="Symbology">
  <pipe>
    <rasterrenderer type="singlebandpseudocolor" band="{band}" classificationMin="{vmin}" classificationMax="{vmax}" alphaBand="-1" opacity="1">
      <rastershader>
        <colorrampshader colorRampType="{interpolation}" classificationMode="1" clip="0">
{items_xml}
        </colorrampshader>
      </rastershader>
    </rasterrenderer>
  </pipe>
</qgis>
"""
    out_path.write_text(qml, encoding="utf-8")


def write_arcgis_clr(out_path: Path, entries: list[tuple[int, str, str]]):
    """Gera arquivo .clr padrao Esri ArcGIS Pro (Valor R G B)."""
    lines = []
    for val, _label, hex_col in entries:
        r, g, b = hex_to_rgb(hex_col)
        lines.append(f"{val} {r} {g} {b}")
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# 1. ESA WorldCover v200 (11 classes)
ESA_CLASSES = [
    (10, "10 - Tree cover (Floresta)", "#006400"),
    (20, "20 - Shrubland (Arbustiva)", "#ffbb22"),
    (30, "30 - Grassland (Pastagem/Campo)", "#ffff4c"),
    (40, "40 - Cropland (Agricultura)", "#f096ff"),
    (50, "50 - Built-up (Area Urbana)", "#fa0000"),
    (60, "60 - Bare / sparse vegetation (Solo Exposto)", "#b4b4b4"),
    (70, "70 - Snow and ice (Neve e Gelo)", "#f0f0f0"),
    (80, "80 - Permanent water bodies (Agua)", "#0064c8"),
    (90, "90 - Herbaceous wetland (Area Umida)", "#0096a0"),
    (95, "95 - Mangroves (Manguezais)", "#00cf75"),
    (100, "100 - Moss and lichen (Musgos/Liquens)", "#fae6a0"),
]

# 2. MODIS MCD12Q1 IGBP (17 classes)
MODIS_CLASSES = [
    (1, "1 - Evergreen Needleleaf Forests", "#05450a"),
    (2, "2 - Evergreen Broadleaf Forests", "#086a10"),
    (3, "3 - Deciduous Needleleaf Forests", "#54a708"),
    (4, "4 - Deciduous Broadleaf Forests", "#78d203"),
    (5, "5 - Mixed Forests", "#009900"),
    (6, "6 - Closed Shrublands", "#c6b044"),
    (7, "7 - Open Shrublands", "#dcd159"),
    (8, "8 - Woody Savannas", "#dade48"),
    (9, "9 - Savannas", "#fbff13"),
    (10, "10 - Grasslands", "#b6ff05"),
    (11, "11 - Permanent Wetlands", "#27ff87"),
    (12, "12 - Croplands", "#c24f44"),
    (13, "13 - Urban and Built-up Lands", "#a5a5a5"),
    (14, "14 - Cropland/Natural Vegetation Mosaics", "#ff6d4c"),
    (15, "15 - Permanent Snow and Ice", "#69fff8"),
    (16, "16 - Barren", "#f9ffa4"),
    (17, "17 - Water Bodies", "#1c0dff"),
]

# 3. Hansen LossYear v1.13 (Banda 2: 0 transparente, 1=2001 a 25=2025)
HANSEN_ULTIMO_ANO = 25  # lossyear maximo do UMD/hansen/global_forest_change_2025_v1_13
HANSEN_LOSS_QML = [
    (0, "0 - Sem perda florestal", "#000000", 0),
    (1, "2001", "#ffff00", 255),
    (7, "2007", "#ffcc00", 255),
    (13, "2013", "#ff8000", 255),
    (19, "2019", "#ff3300", 255),
    (HANSEN_ULTIMO_ANO, str(2000 + HANSEN_ULTIMO_ANO), "#cc0000", 255),
]
HANSEN_LOSS_CLR = [
    (y, f"Ano {2000 + y}", f"#ff{int(round(255 * (1 - (y - 1) / (HANSEN_ULTIMO_ANO - 1)))):02x}00")
    for y in range(1, HANSEN_ULTIMO_ANO + 1)
]

# 4. OpenLandMap Carbono Organico do Solo (Banda 1: 0cm, escala x2 g/kg)
SOC_QML = [
    (0, "0 g/kg", "#ffffa0", 255),
    (10, "5 g/kg", "#f7fcb9", 255),
    (20, "10 g/kg", "#d9f0a3", 255),
    (40, "20 g/kg", "#addd8e", 255),
    (60, "30 g/kg", "#78c679", 255),
    (80, "40 g/kg", "#41ab5d", 255),
    (100, "50 g/kg", "#238443", 255),
    (120, "60+ g/kg", "#005a32", 255),
]
SOC_CLR = [(val, lbl, col) for val, lbl, col, _ in SOC_QML]


def gerar_qml_para_mosaicos():
    """Grava um .qml com o mesmo nome de cada mosaico .vrt (uma AOI por arquivo).
    O QGIS aplica automaticamente o estilo <nome>.qml ao abrir <nome>.vrt."""
    estilos = {
        "esa_worldcover_30m": lambda q: write_qgis_paletted_qml(q, ESA_CLASSES, band=1),
        "modis_lulc_timeseries_500m": lambda q: write_qgis_paletted_qml(q, MODIS_CLASSES, band=1),
        "hansen_gfc_30m": lambda q: write_qgis_pseudocolor_qml(
            q, HANSEN_LOSS_QML, band=2, vmin=0, vmax=HANSEN_ULTIMO_ANO
        ),
        "openlandmap_soc_250m": lambda q: write_qgis_pseudocolor_qml(q, SOC_QML, band=1, vmin=0, vmax=120),
    }
    n = 0
    for tema, escrever in estilos.items():
        for vrt in sorted(FINAL_RAS.glob(f"{tema}_*_albers.vrt")):
            escrever(vrt.with_suffix(".qml"))
            n += 1
    if n == 0:
        print("[AVISO] Nenhum mosaico .vrt encontrado; rode antes o 03b_mosaic_rasters.py.")
    return n


if __name__ == "__main__":
    # Gera QML (QGIS) com nomes identicos aos mosaicos finais, para todas as AOIs
    n_qml = gerar_qml_para_mosaicos()

    # Gera CLR (ArcGIS Pro)
    write_arcgis_clr(FINAL_RAS / "esa_worldcover_arcgis.clr", ESA_CLASSES)
    write_arcgis_clr(FINAL_RAS / "modis_lulc_igbp_arcgis.clr", MODIS_CLASSES)
    write_arcgis_clr(FINAL_RAS / "hansen_lossyear_arcgis.clr", HANSEN_LOSS_CLR)
    write_arcgis_clr(FINAL_RAS / "openlandmap_soc_arcgis.clr", SOC_CLR)

    print(f"[OK] {n_qml} estilo(s) .qml (QGIS) e 4 paletas .clr (ArcGIS Pro) gerados em 'data/final_rasters/'!")