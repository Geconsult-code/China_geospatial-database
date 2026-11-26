import argparse
import os
import re
import sys
from pathlib import Path

import ee
from dotenv import load_dotenv

load_dotenv()
PROJECT_ID = os.getenv("GCP_PROJECT_ID", "mbmeira71")
PROVINCE = os.getenv("TARGET_PROVINCE", "Yunnan")
ee.Initialize(project=PROJECT_ID)

RASTER_DIR = Path("data/raw/rasters")
RASTER_DIR.mkdir(parents=True, exist_ok=True)

# China Albers Equal Area Conic (mesmo CRS usado em 03_build_geodb.py)
CHINA_ALBERS_WKT = (
    'PROJCS["China_Albers_Equal_Area_Conic",'
    'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],'
    'PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433]],'
    'PROJECTION["Albers_Conic_Equal_Area"],'
    'PARAMETER["latitude_of_center",0],PARAMETER["longitude_of_center",105],'
    'PARAMETER["standard_parallel_1",25],PARAMETER["standard_parallel_2",47],'
    'PARAMETER["false_easting",0],PARAMETER["false_northing",0],'
    'UNIT["metre",1]]'
)

# Valor de NoData para todas as exportacoes (uint8). 0 e valor valido em
# varios temas (ex.: Hansen lossyear = 0 -> sem perda), por isso usamos 255.
NODATA = 255

# Hansen Global Forest Change v1.13 (perda florestal 2001-2025; lossyear 1..25)
HANSEN_ASSET = "UMD/hansen/global_forest_change_2025_v1_13"

TEMAS_DISPONIVEIS = ["modis", "esa", "hansen", "soc"]

# Sufixos administrativos usados no GAUL 2015 que podem nao existir no GAUL 2025
SUFIXOS_ADM = r"\s+(Sheng|Shi|Zizhiqu|Huizu Zizhiqu|Weiwuer Zizhiqu|Zhuangzu Zizhiqu)$"


def obter_aoi(nome_provincia: str) -> ee.FeatureCollection:
    """Retorna a provincia do FAO GAUL 2025 (campos GAUL0_NAME / GAUL1_NAME).

    Aborta se a selecao vier vazia, evitando exportar o globo inteiro mascarado.
    """
    china = ee.FeatureCollection("FAO/GAUL/2025/level1").filter(
        ee.Filter.eq("ISO3_CODE", "CHN")
    )

    aoi = china.filter(ee.Filter.eq("GAUL1_NAME", nome_provincia))
    if aoi.size().getInfo() == 0:
        nome_base = re.sub(SUFIXOS_ADM, "", nome_provincia).strip()
        aoi = china.filter(ee.Filter.stringContains("GAUL1_NAME", nome_base))

    n = aoi.size().getInfo()
    if n == 0:
        nomes = sorted(china.aggregate_array("GAUL1_NAME").getInfo())
        print(f"[ERRO] Provincia '{nome_provincia}' nao encontrada no GAUL 2025.")
        print("Nomes disponiveis:", ", ".join(nomes))
        sys.exit(1)

    nomes = aoi.aggregate_array("GAUL1_NAME").getInfo()
    print(f"[AOI] {n} feicao(oes) selecionada(s): {nomes}")
    if n > 1:
        print("[AVISO] Mais de uma feicao selecionada; ajuste TARGET_PROVINCE se necessario.")
    return aoi


def exportar(image: ee.Image, descricao: str, prefixo: str, region, scale: int):
    """Exporta em China Albers, grade ancorada na origem do CRS (pixels alinhados
    entre tiles e entre temas de mesma resolucao), com NoData = 255."""
    ee.batch.Export.image.toDrive(
        image=image,
        description=descricao,
        folder="China_Geodatabase_Exports",
        fileNamePrefix=prefixo,
        region=region,
        crs=CHINA_ALBERS_WKT,
        crsTransform=[scale, 0, 0, 0, -scale, 0],
        maxPixels=1e13,
        fileFormat="GeoTIFF",
        formatOptions={"noData": NODATA},
    ).start()


def exportar_rasters_provincia(
    nome_provincia: str = PROVINCE,
    anos_lulc: list[int] = [2001, 2005, 2010, 2015, 2020, 2023],
    temas: list[str] = TEMAS_DISPONIVEIS,
):
    aoi = obter_aoi(nome_provincia)
    geom = aoi.geometry()
    # Retangulo envolvente calculado JA em Albers: cobre todo o raster exportado,
    # inclusive os cantos, que assim tambem recebem NoData.
    region = geom.bounds(1, ee.Projection(CHINA_ALBERS_WKT))
    sufixo = re.sub(SUFIXOS_ADM, "", nome_provincia).strip().replace(" ", "_")

    def preparar(img: ee.Image) -> ee.Image:
        # Recorta pela provincia e grava fora dela / pixels mascarados como 255.
        # sameFootprint=False e necessario: com o padrao (True), o unmask nao
        # preenche fora da area do clip e o GEE grava esses pixels como 0.
        return img.clip(geom).unmask(NODATA, False).toUint8()

    if "modis" in temas:
        exportar_modis(anos_lulc, region, sufixo, preparar)
    if "esa" in temas:
        exportar_esa(region, sufixo, preparar)
    if "hansen" in temas:
        exportar_hansen(region, sufixo, preparar)
    if "soc" in temas:
        exportar_soc(region, sufixo, preparar)
    print(f"\nAcompanhe as {len(temas)} tarefa(s) em: https://code.earthengine.google.com/tasks")


def exportar_modis(anos_lulc, region, sufixo, preparar):
    # 1. Serie Temporal de Uso do Solo (MODIS MCD12Q1 v061 - IGBP 17 classes, 500m)
    modis_col = ee.ImageCollection("MODIS/061/MCD12Q1")
    bandas_lulc = [
        modis_col.filter(ee.Filter.calendarRange(ano, ano, "year"))
        .first()
        .select("LC_Type1")
        .rename(f"LULC_IGBP_{ano}")
        for ano in anos_lulc
    ]
    exportar(
        preparar(ee.Image.cat(bandas_lulc)),
        f"MODIS_LULC_Stack_{sufixo}",
        "modis_lulc_timeseries_500m",
        region,
        500,
    )
    print(f"[GEE Task Iniciada] Serie Temporal Uso do Solo MCD12Q1 ({anos_lulc})")


def exportar_esa(region, sufixo, preparar):
    # 2. ESA WorldCover (10m nativo -> 30m, moda para variavel categorica)
    worldcover = (
        ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
        .reduceResolution(reducer=ee.Reducer.mode(), maxPixels=16)
    )
    exportar(preparar(worldcover), f"ESA_WorldCover_{sufixo}", "esa_worldcover_30m", region, 30)
    print("[GEE Task Iniciada] ESA WorldCover (30m)")


def exportar_hansen(region, sufixo, preparar):
    # 3. Hansen Global Forest Change v1.13 (30m - 2000 a 2025)
    # lossyear vem mascarado onde nao houve perda; volta a ser 0 (= sem perda)
    # antes do recorte, para nao ser confundido com NoData.
    img = ee.Image(HANSEN_ASSET)
    hansen = img.select("treecover2000").addBands(img.select("lossyear").unmask(0))
    exportar(preparar(hansen), f"Hansen_GFC_{sufixo}", "hansen_gfc_30m", region, 30)
    print("[GEE Task Iniciada] Hansen v1.13 Treecover2000 & LossYear 2001-2025 (30m)")


def exportar_soc(region, sufixo, preparar):
    # 4. OpenLandMap Carbono Organico do Solo (0, 10 e 30 cm, 250m)
    soc = (
        ee.Image("OpenLandMap/SOL/SOL_ORGANIC-CARBON_USDA-6A1C_M/v02")
        .select(["b0", "b10", "b30"])
        .rename(["soc_0cm", "soc_10cm", "soc_30cm"])
    )
    exportar(preparar(soc), f"OpenLandMap_SOC_{sufixo}", "openlandmap_soc_250m", region, 250)
    print("[GEE Task Iniciada] OpenLandMap Carbono Organico do Solo (250m)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Exporta rasters da provincia via Google Earth Engine.")
    parser.add_argument(
        "--temas",
        nargs="+",
        choices=TEMAS_DISPONIVEIS,
        default=TEMAS_DISPONIVEIS,
        help="Temas a exportar (padrao: todos). Ex.: --temas hansen",
    )
    args = parser.parse_args()
    exportar_rasters_provincia(temas=args.temas)
