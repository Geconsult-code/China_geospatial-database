from pathlib import Path
import xml.etree.ElementTree as ET
import rasterio

PROC_RAS = Path("data/processed_rasters")
FINAL_RAS = Path("data/final_rasters")
FINAL_RAS.mkdir(parents=True, exist_ok=True)

TEMAS = [
    "modis_lulc_timeseries_500m",
    "esa_worldcover_30m",
    "hansen_gfc_30m",
    "openlandmap_soc_250m",
]


def criar_vrt_mosaico(prefixo: str):
    tiles = sorted(PROC_RAS.glob(f"{prefixo}*_albers.tif"))
    if not tiles:
        print(f"[PULADO] Nenhum tile encontrado para: {prefixo}")
        return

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

    out_vrt = FINAL_RAS / f"{prefixo}_yunnan_albers.vrt"
    tree = ET.ElementTree(vrt_root)
    ET.indent(tree, space="  ")
    tree.write(out_vrt, encoding="utf-8", xml_declaration=True)

    # Copia o estilo .qml correspondente para o mesmo nome do .vrt se existir
    qml_src = FINAL_RAS / f"{prefixo}_yunnan_albers.qml"
    qml_dst = FINAL_RAS / f"{prefixo}_yunnan_albers.vrt.qml"
    if qml_src.exists() and not qml_dst.exists():
        qml_dst.write_text(qml_src.read_text(encoding="utf-8"), encoding="utf-8")

    print(f"[OK] Mosaico Virtual criado ({len(tiles)} tiles): {out_vrt.name}")


if __name__ == "__main__":
    print("=== Gerando Mosaicos Virtuais (VRT) sem limite de RAM ===")
    for tema in TEMAS:
        criar_vrt_mosaico(tema)
    print("\nConcluido! Arraste os arquivos .vrt de 'data/final_rasters/' para o QGIS ou ArcGIS Pro.")