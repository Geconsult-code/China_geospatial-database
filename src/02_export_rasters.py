import os
from pathlib import Path
import ee
from dotenv import load_dotenv

load_dotenv()
PROJECT_ID = os.getenv("GCP_PROJECT_ID", "mbmeira71")
PROVINCE = os.getenv("TARGET_PROVINCE", "Yunnan Sheng")
ee.Initialize(project=PROJECT_ID)

RASTER_DIR = Path("data/raw/rasters")
RASTER_DIR.mkdir(parents=True, exist_ok=True)


def exportar_rasters_provincia(
    nome_provincia_gaul: str = PROVINCE,
    anos_lulc: list[int] = [2001, 2005, 2010, 2015, 2020, 2023],
):
    aoi = (
        ee.FeatureCollection("FAO/GAUL/2025/level1")
        .filter(ee.Filter.eq("ADM0_NAME", "China"))
        .filter(ee.Filter.eq("ADM1_NAME", nome_provincia_gaul))
    )
    region = aoi.geometry().bounds()

    # 1. Serie Temporal Anual de Uso do Solo (MODIS MCD12Q1 v061 - IGBP 17 classes, 500m)
    modis_col = ee.ImageCollection("MODIS/061/MCD12Q1")
    bandas_lulc = [
        modis_col.filter(ee.Filter.calendarRange(ano, ano, "year"))
        .first()
        .select("LC_Type1")
        .rename(f"LULC_IGBP_{ano}")
        .toUint8()
        for ano in anos_lulc
    ]
    lulc_stack = ee.Image.cat(bandas_lulc).clip(aoi)

    ee.batch.Export.image.toDrive(
        image=lulc_stack,
        description=f"MODIS_LULC_Stack_{nome_provincia_gaul.replace(' ', '_')}",
        folder="China_Geodatabase_Exports",
        fileNamePrefix="modis_lulc_timeseries_500m",
        region=region,
        scale=500,
        crs="EPSG:4326",
        maxPixels=1e13,
        fileFormat="GeoTIFF",
    ).start()
    print(f"[GEE Task Iniciada] Serie Temporal Uso do Solo MCD12Q1 ({anos_lulc})")

    # 2. Mapa de Uso e Cobertura do Solo de Alta Resolucao (ESA WorldCover 10m -> reamostrado a 30m)
    worldcover = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map").clip(aoi).toUint8()
    ee.batch.Export.image.toDrive(
        image=worldcover,
        description=f"ESA_WorldCover_{nome_provincia_gaul.replace(' ', '_')}",
        folder="China_Geodatabase_Exports",
        fileNamePrefix="esa_worldcover_30m",
        region=region,
        scale=30,
        crs="EPSG:4326",
        maxPixels=1e13,
        fileFormat="GeoTIFF",
    ).start()
    print("[GEE Task Iniciada] ESA WorldCover (30m)")

    # 3. Hansen Global Forest Change (30m - 2000 a 2023)
    hansen = ee.Image("UMD/hansen/global_forest_change_2023_v1_11").clip(aoi)
    ee.batch.Export.image.toDrive(
        image=hansen.select(["treecover2000", "lossyear"]).toUint8(),
        description=f"Hansen_GFC_{nome_provincia_gaul.replace(' ', '_')}",
        folder="China_Geodatabase_Exports",
        fileNamePrefix="hansen_gfc_30m",
        region=region,
        scale=30,
        crs="EPSG:4326",
        maxPixels=1e13,
        fileFormat="GeoTIFF",
    ).start()
    print("[GEE Task Iniciada] Hansen Treecover2000 & LossYear (30m)")

    # 4. OpenLandMap Carbono Organico do Solo (0-30cm, 250m)
    soc = (
        ee.Image("OpenLandMap/SOL/SOL_ORGANIC-CARBON_USDA-6A1C_M/v02")
        .select(["b0", "b10", "b30"])
        .rename(["soc_0cm", "soc_10cm", "soc_30cm"])
        .clip(aoi)
    )
    ee.batch.Export.image.toDrive(
        image=soc,
        description=f"OpenLandMap_SOC_{nome_provincia_gaul.replace(' ', '_')}",
        folder="China_Geodatabase_Exports",
        fileNamePrefix="openlandmap_soc_250m",
        region=region,
        scale=250,
        crs="EPSG:4326",
        maxPixels=1e13,
        fileFormat="GeoTIFF",
    ).start()
    print("[GEE Task Iniciada] OpenLandMap Carbono Organico do Solo (250m)")
    print("\nAcompanhe as 4 tarefas em: https://code.earthengine.google.com/tasks")


if __name__ == "__main__":
    exportar_rasters_provincia()