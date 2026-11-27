import re
from collections import defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET
import rasterio

PROC_RAS = Path("data/processed_rasters")
FINAL_RAS = Path("data/final_rasters")
FINAL_RAS.mkdir(parents=True, exist_ok=True)

# Arquivos exportados antes da introducao do identificador de AOI (ex.:
# "esa_worldcover_30m_albers.tif") pertencem a Yunnan.
TAG_LEGADO = "yunnan"

TEMAS = [
    "modis_lulc_timeseries_500m",
    "esa_worldcover_30m",
    "hansen_gfc_30m",
    "openlandmap_soc_250m",
]


def agrupar_por_aoi(prefixo: str) -> dict[str, list[Path]]:
    """Agrupa os tiles de um tema pelo identificador da AOI.

    Nomes aceitos: <tema>[_<aoi>][-<linha>-<coluna>]_albers.tif
    """
    padrao = re.compile(
        rf"^{re.escape(prefixo)}(?:_(?P<tag>[a-z0-9_]+?))?(?:-\d+-\d+)?_albers\.tif$"
    )
    grupos: dict[str, list[Path]] = defaultdict(list)
    for t in sorted(PROC_RAS.glob(f"{prefixo}*_albers.tif")):
        m = padrao.match(t.name.lower())
        if m:
            grupos[m.group("tag") or TAG_LEGADO].append(t)
    return grupos


def criar_vrt_mosaico(prefixo: str, tag: str, tiles: list[Path]):

    # 1. Calcular o bounding box global e resolucao a partir dos cabecalhos dos tiles
    metas = []
    min_x, min_y = float("inf"), float("inf")
    max_x, max_y = float("-inf"), float("-inf")

    for t in tiles:
        with rasterio.open(t) as src:
            b = src.bounds
            min_x, min_y = min(min_x, b.left), min(min_y, b.bottom)
            max_x, max_y = max(max_x, b.right), max(max_y, b.top)
            metas.append({
                "path": t.resolve(),
                "bounds": b,
                "width": src.width,
                "height": src.height,
                "res_x": src.transform.a,
                "res_y": abs(src.transform.e),
                "count": src.count,
                "dtype": src.dtypes[0],
                "crs_wkt": src.crs.to_wkt(),
                "nodata": src.nodata,
            })

    ref = metas[0]
    res_x, res_y = ref["res_x"], ref["res_y"]
    total_w = int(round((max_x - min_x) / res_x))
    total_h = int(round((max_y - min_y) / res_y))

    # Mapeamento de tipos rasterio -> GDAL VRT
    dtype_map = {
        "uint8": "Byte",
        "uint16": "UInt16",
        "int16": "Int16",
        "uint32": "UInt32",
        "int32": "Int32",
        "float32": "Float32",
        "float64": "Float64",
    }
    gdal_dtype = dtype_map.get(ref["dtype"], "Byte")

    # 2. Montar XML do VRT (Virtual Dataset)
    vrt_root = ET.Element("VRTDataset", rasterXSize=str(total_w), rasterYSize=str(total_h))
    srs = ET.SubElement(vrt_root, "SRS")
    srs.text = ref["crs_wkt"]
    gt = ET.SubElement(vrt_root, "GeoTransform")
    gt.text = f"{min_x}, {res_x}, 0.0, {max_y}, 0.0, {-res_y}"

    for band_idx in range(1, ref["count"] + 1):
        band_el = ET.SubElement(vrt_root, "VRTRasterBand", dataType=gdal_dtype, band=str(band_idx))
        if ref["nodata"] is not None:
            nd = ET.SubElement(band_el, "NoDataValue")
            nd.text = str(ref["nodata"])

        for m in metas:
            dst_x_off = int(round((m["bounds"].left - min_x) / res_x))
            dst_y_off = int(round((max_y - m["bounds"].top) / res_y))

            src_el = ET.SubElement(band_el, "SimpleSource")
            fname = ET.SubElement(src_el, "SourceFilename", relativeToVRT="0")
            fname.text = str(m["path"])
            sband = ET.SubElement(src_el, "SourceBand")
            sband.text = str(band_idx)
            ET.SubElement(src_el, "SrcRect", xOff="0", yOff="0", xSize=str(m["width"]), ySize=str(m["height"]))
            ET.SubElement(src_el, "DstRect", xOff=str(dst_x_off), yOff=str(dst_y_off), xSize=str(m["width"]), ySize=str(m["height"]))

    out_vrt = FINAL_RAS / f"{prefixo}_{tag}_albers.vrt"
    tree = ET.ElementTree(vrt_root)
    ET.indent(tree, space="  ")
    tree.write(out_vrt, encoding="utf-8", xml_declaration=True)

    print(f"[OK] Mosaico Virtual criado ({len(tiles)} tiles): {out_vrt.name}")


if __name__ == "__main__":
    print("=== Gerando Mosaicos Virtuais (VRT) sem limite de RAM ===")
    for tema in TEMAS:
        grupos = agrupar_por_aoi(tema)
        if not grupos:
            print(f"[PULADO] Nenhum tile encontrado para: {tema}")
        for tag, tiles in grupos.items():
            criar_vrt_mosaico(tema, tag, tiles)
    print("\nConcluido! Arraste os arquivos .vrt de 'data/final_rasters/' para o QGIS ou ArcGIS Pro.")