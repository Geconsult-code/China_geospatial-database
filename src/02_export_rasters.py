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


def _slug(texto: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", texto.lower()).strip("_")


def obter_aoi(nome_provincia: str, distritos: list[str] | None = None) -> ee.FeatureCollection:
    """Retorna a AOI a partir do FAO GAUL 2025.

    - Sem `distritos`: a provincia inteira (level1, campo GAUL1_NAME).
    - Com `distritos`: a uniao das unidades de 2o nivel (level2, campo GAUL2_NAME)
      dentro da provincia, por exemplo condados/distritos.

    Aborta se algo nao for encontrado, evitando exportar o globo inteiro mascarado.
    """
    nome_base = re.sub(SUFIXOS_ADM, "", nome_provincia).strip()

    if not distritos:
        china = ee.FeatureCollection("FAO/GAUL/2025/level1").filter(
            ee.Filter.eq("ISO3_CODE", "CHN")
        )
        aoi = china.filter(ee.Filter.eq("GAUL1_NAME", nome_provincia))
        if aoi.size().getInfo() == 0:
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
            print("[AVISO] Mais de uma feicao selecionada; ajuste a provincia se necessario.")
        return aoi

    # Unidades de 2o nivel dentro da provincia
    nivel2 = (
        ee.FeatureCollection("FAO/GAUL/2025/level2")
        .filter(ee.Filter.eq("ISO3_CODE", "CHN"))
        .filter(ee.Filter.stringContains("GAUL1_NAME", nome_base))
    )
    if nivel2.size().getInfo() == 0:
        print(f"[ERRO] Provincia '{nome_provincia}' nao encontrada no GAUL 2025 level2.")
        sys.exit(1)

    selecionadas = []
    faltando = []
    for nome in distritos:
        fc = nivel2.filter(ee.Filter.stringContains("GAUL2_NAME", nome))
        achados = fc.aggregate_array("GAUL2_NAME").getInfo()
        if not achados:
            faltando.append(nome)
        else:
            if len(achados) > 1:
                print(f"[AVISO] '{nome}' corresponde a mais de uma unidade: {achados}")
            selecionadas.append(fc)
            print(f"[AOI] '{nome}' -> {achados}")

    if faltando:
        nomes = sorted(nivel2.aggregate_array("GAUL2_NAME").getInfo())
        print(f"[ERRO] Nao encontrado(s) em {nome_base} (GAUL 2025 level2): {faltando}")
        print(f"Unidades de 2o nivel disponiveis em {nome_base}:", ", ".join(nomes))
        sys.exit(1)

    aoi = selecionadas[0]
    for fc in selecionadas[1:]:
        aoi = aoi.merge(fc)
    area_km2 = aoi.geometry().area(100).divide(1e6).getInfo()
    print(f"[AOI] {aoi.size().getInfo()} unidade(s) em {nome_base}, area total ~{area_km2:,.0f} km2")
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
    distritos: list[str] | None = None,
    tag: str | None = None,
):
    aoi = obter_aoi(nome_provincia, distritos)
    geom = aoi.geometry()
    # Retangulo envolvente calculado JA em Albers: cobre todo o raster exportado,
    # inclusive os cantos, que assim tambem recebem NoData.
    region = geom.bounds(1, ee.Projection(CHINA_ALBERS_WKT))
    # Identificador da AOI usado nos nomes dos arquivos (ex.: "yunnan", "zhangye_cdm")
    sufixo = _slug(tag or re.sub(SUFIXOS_ADM, "", nome_provincia))
    print(f"[AOI] Identificador dos arquivos: '{sufixo}'")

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
        f"modis_lulc_timeseries_500m_{sufixo}",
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
    exportar(preparar(worldcover), f"ESA_WorldCover_{sufixo}", f"esa_worldcover_30m_{sufixo}", region, 30)
    print("[GEE Task Iniciada] ESA WorldCover (30m)")


def exportar_hansen(region, sufixo, preparar):
    # 3. Hansen Global Forest Change v1.13 (30m - 2000 a 2025)
    # lossyear vem mascarado onde nao houve perda; volta a ser 0 (= sem perda)
    # antes do recorte, para nao ser confundido com NoData.
    img = ee.Image(HANSEN_ASSET)
    hansen = img.select("treecover2000").addBands(img.select("lossyear").unmask(0))
    exportar(preparar(hansen), f"Hansen_GFC_{sufixo}", f"hansen_gfc_30m_{sufixo}", region, 30)
    print("[GEE Task Iniciada] Hansen v1.13 Treecover2000 & LossYear 2001-2025 (30m)")


def exportar_soc(region, sufixo, preparar):
    # 4. OpenLandMap Carbono Organico do Solo (0, 10 e 30 cm, 250m)
    soc = (
        ee.Image("OpenLandMap/SOL/SOL_ORGANIC-CARBON_USDA-6A1C_M/v02")
        .select(["b0", "b10", "b30"])
        .rename(["soc_0cm", "soc_10cm", "soc_30cm"])
    )
    exportar(preparar(soc), f"OpenLandMap_SOC_{sufixo}", f"openlandmap_soc_250m_{sufixo}", region, 250)
    print("[GEE Task Iniciada] OpenLandMap Carbono Organico do Solo (250m)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Exporta rasters de uma provincia (ou de distritos/condados dela) via Google Earth Engine."
    )
    parser.add_argument(
        "--provincia",
        default=PROVINCE,
        help="Provincia no GAUL 2025 (padrao: TARGET_PROVINCE do .env). Ex.: Gansu",
    )
    parser.add_argument(
        "--distritos",
        nargs="+",
        default=None,
        help="Unidades de 2o nivel do GAUL 2025 dentro da provincia. Ex.: --distritos Ganzhou Linze Gaotai",
    )
    parser.add_argument(
        "--tag",
        default=None,
        help="Identificador da AOI nos nomes dos arquivos (padrao: nome da provincia). Ex.: zhangye_cdm",
    )
    parser.add_argument(
        "--temas",
        nargs="+",
        choices=TEMAS_DISPONIVEIS,
        default=TEMAS_DISPONIVEIS,
        help="Temas a exportar (padrao: todos). Ex.: --temas hansen",
    )
    args = parser.parse_args()
    exportar_rasters_provincia(
        nome_provincia=args.provincia,
        temas=args.temas,
        distritos=args.distritos,
        tag=args.tag,
    )
